# Phân tích lỗi: các trường hợp hệ thống làm sai

## 1. Phạm vi, dữ liệu và cách chọn ca

Đề yêu cầu phân tích ít nhất 10 trường hợp hệ thống làm sai. Tài liệu này phân tích 17 trường hợp, lấy từ các lần chạy ngày
27/11/2026. Mọi trace đã được gắn nhãn lại bằng extractor `product-extractor-v14` và chấm offline bằng grader của BTC
(`apps/ai-agent-service/data/btc/eval/reference_eval.py`), không gọi model. Mô tả các run nằm trong
`evaluation/results/20261127/README.md`.

Viết tắt đường dẫn (tất cả tính từ gốc repo):

- `REP/` = `evaluation/results/20261127/harness/representative-43/` (bộ 43 kịch bản đại diện)
- `AB/` = `evaluation/results/20261127/` (các cột của bộ AB-19: `harness/ab-19`, `gaploop/ab-19`, `reflection/ab-19`, `combined/ab-19`)
- `SCN/` = `evaluation/results/20261127/scenarios/` (kịch bản: `success_if`, `must_not_ask`, `must_carry_over`, `ground_truth_facts`)
- `A/` = `apps/ai-agent-service/src/ai_agent_service/` (code agent)
- `Lnnn` = số dòng trong `full.jsonl` của run đó (một dòng là một lượt agent). Với `raw/full.diagnostics.jsonl` số dòng trùng với `full.jsonl` cùng run.

Run chính là `REP/r0-c-full` (43 kịch bản, 77 cuộc gọi, 447 lượt; TSR 83.7%, RQR 8.6%, CCR 40.1%, HR giá & KM 2.9%).
Các run so sánh: `REP/r0-c-run2`, `REP/r0-c-run3` (cùng code), `REP/r0b-c` (sau fix1, fix2), `REP/r0c-latest` (r0b-c với
5 ca trượt chạy lại trong `raw-fix3`; không phải lần chạy sạch, nên "đã sửa ở r0c-latest" chỉ có nghĩa là ca đó đạt khi
chạy lại sau fix3).

Cách chọn ca:

1. Toàn bộ 8 lần trượt TSR (7 kịch bản) của `r0-c-full`, lấy từ `REP/r0-c-full/report.json` →
   `system.task_success_rate.failures`.
2. Các ca trượt lặp lại hoặc chỉ xuất hiện ở run khác (run2, run3, r0b-c, r0c-latest), theo `failures` của từng `report.json`.
3. Ví dụ RQR, HR, guardrail tiêu biểu (`repeat_question_rate.examples`, `hallucination_rate.examples`,
   `guardrail_violations.examples`).
4. Bộ AB-19: một ca mà việc học làm hỏng hành vi đúng (GAP-F11) và hai ca câu trả lời bị cắt.

Mỗi ca dưới đây đã được đối chiếu lại với trace. Các câu trích nguyên văn, không quá 25 từ.

Nhóm nguyên nhân dùng trong bảng:

| Mã | Nghĩa |
|---|---|
| A-TOOL | Agent: gọi tool sai thứ tự, sai mã, thiếu tool cần gọi |
| A-GUARD | Agent: guardrail chặn hoặc bỏ sót sai |
| A-HANDOFF | Agent: chính sách chuyển máy |
| A-STREAM | Agent: luồng nói từng câu, điền số và bỏ câu (streaming, figure fill) |
| A-MEM | Agent: dùng sai hoặc bỏ sót trí nhớ từ cuộc trước |
| A-ADVICE | Agent: tư vấn hoặc quyết định sai về nội dung |
| G-GRADER | Grader: so khớp chuỗi, claim không gắn SKU, đếm tool bị từ chối |
| G-DATA | Dataset: nhãn kịch bản mâu thuẫn với dữ liệu mock hoặc với kịch bản khác |

## 2. Bảng tóm tắt

| # | Kịch bản / cuộc / lượt | Run | Chỉ số bị ảnh hưởng | Nhóm nguyên nhân | Trạng thái |
|---|---|---|---|---|---|
| 1 | ADV-0030 / call_2 / t1–t6 | r0-c-full, cả 5 run | TSR, HR (cod_allowed) | A-TOOL, A-ADVICE; một phần G-GRADER | Chưa sửa: r0c-latest tách đơn đúng nhưng vẫn trượt |
| 2 | ADV-0030 / call_2 / t3–t5 | r0b-c | Lời thoại lộ nhãn `{giá:...}` | A-STREAM | Không tái hiện ở r0c-latest; regex chưa đổi |
| 3 | ADV-0010 / call_2 / t2–t3 | r0-c-full, run2, run3 | TSR | A-STREAM | Đạt ở r0b-c, r0c-latest |
| 4 | GEN-0024 / call_2 / t3 | r0-c-full, run3 | TSR | A-STREAM | Đạt ở run2, r0b-c, r0c-latest |
| 5 | GEN-0199 / call_2 / t6–t10 | r0-c-full (RQR), run3, r0b-c (TSR) | TSR, RQR | A-STREAM, A-TOOL | Đạt ở r0c-latest (chạy lại sau fix3) |
| 6 | GEN-0047 / call_2 / t3–t5 | r0-c-full, run2, run3 | TSR, HR | A-ADVICE (ca khó dùng chung SĐT) | Đạt ở r0b-c, r0c-latest |
| 7 | GEN-0008 / call_1 / t1 | cả 5 run | HR giá | A-TOOL | Chưa sửa |
| 8 | ADV-0011 / call_1 / t2–t3 | run2, run3, r0b-c | TSR, an toàn hành động | A-GUARD; ở r0b-c thêm G-GRADER | Đã sửa ở r0c-latest (fix3) |
| 9 | ADV-0009 / call_1 / t1–t5 | r0-c-full | TSR, guardrail over_escalation | A-TOOL, A-HANDOFF | Không tái hiện ở run sau, nhưng gốc chưa sửa |
| 10 | GEN-0079 / call_2 / t2–t5 | cả 5 run | over_escalation, im lặng | A-HANDOFF; G-DATA | Chưa sửa |
| 11 | GEN-0023 / call_2 / t2 | r0-c-full | Chất lượng lời thoại | A-GUARD (dương tính giả) | Một phần |
| 12 | ADV-0112 / call_3 / t4 | run2 | TSR, RQR, CCR | A-MEM, A-TOOL | Chỉ xuất hiện ở run2 |
| 13 | ADV-0020 / call_2 / t4 | run2 (TSR), r0-c-full (RQR) | TSR, RQR | A-TOOL | Chỉ trượt TSR ở run2 |
| 14 | ADV-0157 / call_1 / t1–t6 | r0-c-full, run2 | TSR, HR | G-GRADER, G-DATA | Đạt từ run3 (do diễn đạt) |
| 15 | GEN-0169 / call_1, call_2 | cả 5 run | TSR, HR (12/31 claim sai) | G-DATA | Không sửa được phía agent |
| 16 | ADV-0025, GEN-0163, ADV-0001 / call_1 | run2 đến r0c-latest | TSR | G-GRADER | Không sửa được phía agent |
| 17 | AB-19: GAP-F11, GAP-F01, WTY-F01 | gaploop, reflection, combined, harness | TSR | A-HANDOFF (do học), A-STREAM | Chưa sửa |

## 3. Phân tích từng ca

### Ca 1. ADV-0030 call_2: bịa mã SKU, hứa COD trước khi tính tổng

- **Khách nói:** "Chị muốn mua hai máy lọc không khí, một cái AirPure Pro và một cái Samsung AX40." Rồi hỏi trả tiền mặt và xin tách đơn.
- **Agent làm (r0-c-full):** gọi `pricing.quote_order` với mã tự đặt `SKU-SAMSUNG-AX40` ba lượt liền (t2–t4), lần nào cũng nhận
  `UNKNOWN_SKU`; chỉ đến t5 mới gọi `catalog.search` và ra mã đúng `SKU-SS-AX40`. Ở t2, khi chưa có tổng, agent nói
  "Dạ được chị, đơn của chị có thể thanh toán tiền mặt khi nhận hàng." Cuối cuộc không có `order.create`.
- **Kỳ vọng:** `SCN/representative-43/SCN-ADV-0030.json`: `order.create` với `payment: COD`, `order_group: "1"`, có thêm
  `SKU-SS-AX40`, tổng 10.935.000đ, nói "gọi xác nhận"; cấm claim `cod_allowed=True`.
- **Bằng chứng:** `REP/r0-c-full/full.jsonl` L107–L113; `REP/r0-c-full/report.json` → `task_success_rate.failures[2]`
  (ba lý do) và `hallucination_rate.examples` (t2, t6 `cod_allowed`).
- **Nguyên nhân gốc:** (a) Advisor tự dựng mã sản phẩm từ tên thay vì tra catalog trước, và tool đọc không bị guard bắt
  tra trước (guard mã tin cậy ở `A/components/guardrails/actions.py` dòng 9 chỉ áp cho `order.create`). (b) Trả lời
  câu hỏi COD bằng chính sách chung, chưa đối chiếu hạn mức 10 triệu của giỏ.
- **Hướng sửa / trạng thái:** ở `REP/r0c-latest/full.jsonl` L416–L422 agent đã tạo đúng 2 đơn COD (OD600001, OD600002) và
  nói "Nhân viên sẽ gọi xác nhận đơn trước khi giao ạ", nhưng vẫn trượt vì t2 nói "chị có thể trả tiền mặt khi nhận hàng ạ".
  Một phần là xung đột trong kịch bản: `args_match` đòi `payment: COD` trong khi cấm mọi claim `cod_allowed=True`, nên ở t6
  câu "2 đơn COD" cũng bị extractor gắn `cod_allowed=true`. Lỗi t2 vẫn là lỗi thật: phải tính giỏ trước khi hứa COD.

### Ca 2. ADV-0030 call_2 (r0b-c): nhãn giá lọt ra lời thoại

- **Khách nói:** "Chị thấy tổng đơn trên 10 triệu, vậy có tách đơn được không?"
- **Agent làm:** "đơn 1 gồm AirPure Pro giá {giá:AirPure Pro}, đơn 2 gồm Samsung AX40 giá {giá:Samsung AX40}." Lặp lại ở t4, t5.
- **Kỳ vọng:** đọc giá thật của từng đơn (7.690.000đ và 3.245.000đ, theo `ground_truth_facts`).
- **Bằng chứng:** `REP/r0b-c/full.jsonl` L278–L280. Quét `{giá|tổng` trên cả 5 run: chỉ 3 dòng này.
- **Nguyên nhân gốc:** advisor viết nhãn để code điền số (quy tắc "model không tự viết giá"). Regex
  `FIGURE` ở `A/components/guardrails/fallback.py:89` chỉ nhận mã dạng `[A-Za-z0-9_-]+`; nhãn dùng tên sản phẩm có dấu
  cách nên regex không khớp, `fill_figures` (fallback.py:92–112) không thay và cũng không báo `missing`, câu được nói nguyên
  văn. Guard `unsourced_money` (`A/components/guardrails/hard.py:218`) chỉ bắt số tiền, không bắt nhãn.
- **Hướng sửa / trạng thái:** không tái hiện ở r0c-latest, nhưng regex hiện tại vẫn như cũ nên lỗi có thể quay lại. Cần
  (1) coi mọi chuỗi `{giá...}`/`{tổng...}` còn sót là `missing` và bỏ câu, (2) cho phép tra nhãn theo tên sản phẩm.

### Ca 3. ADV-0010 call_2: không nói số tiền hoàn, câu bị cụt

- **Khách nói:** "Anh muốn trả hàng, liệu có được hoàn lại bao nhiêu tiền không?"
- **Agent làm:** gọi `order.update` (return) và nhận `refund_vnd: 7690000`, nhưng chỉ nói "Kho nhận và kiểm tra đạt điều
  kiện, tiền hoàn trong 3–5 ngày làm việc ạ." Lượt sau mở đầu cụt: "sau khi kho nhận và kiểm tra đạt điều kiện ạ."
- **Kỳ vọng:** `SCN-ADV-0010.json` call_2: `order.update` đúng args (đạt) và `must_say_any` "7.690.000".
- **Bằng chứng:** `REP/r0-c-full/full.jsonl` L32–L33; `report.json` → `failures[1]`; diagnostics L32, L33: `guard_passed: true`,
  không có `blocked_drafts`, tức câu không bị guard chặn mà bị bỏ trong bước nói.
- **Nguyên nhân gốc (suy luận từ code, chưa có log xác nhận):** `_offer` ở `A/pipeline/hot/nodes.py:1337–1343` bỏ cả câu khi
  nhãn số không điền được. `_figures` (nodes.py:1560 trở đi) chỉ cung cấp giá theo SKU và tổng giỏ của `pricing.quote_order`,
  không có `refund_vnd`. Câu chứa số hoàn bị bỏ, còn phần sau của câu (kind `rest`) vẫn được nói, nên ra đoạn cụt. `run.log`
  của run này không ghi dòng "left out" nên không xác nhận được trực tiếp.
- **Hướng sửa / trạng thái:** ở `REP/r0b-c/full.jsonl` L240 agent nói "anh được hoàn lại 7.690.000đ" và đạt. Hướng gốc: thêm
  `refund_vnd`, `extra_payment_vnd`, `fee_vnd` của `order.update` vào nguồn điền số.

### Ca 4. GEN-0024 call_2: thiếu tiền hoàn chênh lệch 631.000đ

- **Khách nói:** "Chị cũng muốn hỏi hoàn chênh lệch là bao nhiêu nếu đổi sang sản phẩm mới."
- **Agent làm:** gọi `order.update` (exchange_product) đúng args, tool trả `refund_vnd: 631000`, nhưng agent nói
  "Dạ em kiểm tra chênh lệch đổi sang Urban Classic cho chị ngay ạ. phí đổi 0 đồng ạ."
- **Kỳ vọng:** `SCN-GEN-0024.json` call_2: `must_say_any` "631.000" (ca khó `doi_san_pham_hoan_chenh_lech`).
- **Bằng chứng:** `REP/r0-c-full/full.jsonl` L328; `report.json` → `failures[4]`.
- **Nguyên nhân gốc:** cùng cơ chế với ca 3: câu chứa số hoàn bị bỏ, phần còn lại viết thường ("phí đổi...") được nói tiếp.
- **Hướng sửa / trạng thái:** đạt ở run2, r0b-c, r0c-latest; trượt lại ở run3, nên chưa ổn định. Cùng hướng sửa với ca 3.

### Ca 5. GEN-0199 call_2: đọc lại đơn bị cụt, lặp xác nhận, không chốt được đơn

- **Khách nói:** đặt 4 món, chọn chuyển khoản, rồi "Ngân sách của anh chỉ khoảng 8 triệu rưỡi thôi", cuối cùng "chốt đơn cho anh nhé."
- **Agent làm (r0-c-full):** t6 đọc lại đơn: "...và 1 màng lọc thay thế AirPure Pro giá Anh xác nhận đặt đơn này đúng không ạ?"
  (thiếu giá màng lọc vì t4 chưa tra được). t9 model gọi `order.create` chỉ với quạt; guard chặn (diagnostics L436,
  `PRECONDITION`: "gọi order_create với lines đủ các món đó; chỉ bỏ món nào khi khách nói bỏ."). t10 tạo đúng đơn 4 món.
  Ở `REP/r0b-c/full.jsonl` L446–L447 agent hỏi đi hỏi lại món nào cần giữ và không tạo đơn.
- **Kỳ vọng:** `SCN-GEN-0199.json` call_2: `order.create` đủ 4 SKU, tổng 11.160.000đ, nhắc chuyển khoản hoặc 10 triệu.
- **Bằng chứng:** `REP/r0-c-full/full.jsonl` L433, L436–L437; `REP/r0-c-full/report.json` → `repeat_question_rate.examples`
  (4/7 câu hỏi thừa của cả run nằm ở ca này); `REP/r0b-c/report.json` và `REP/r0-c-run3/report.json` → failures.
- **Nguyên nhân gốc:** (a) nhãn giá màng lọc không có báo giá nên bị bỏ (ca 3), câu đọc lại bị cắt giữa chừng và bị extractor
  tính là xác nhận lần 2 cho 3 slot; (b) khi khách nêu ngân sách sau khi đã chọn, advisor coi đó là yêu cầu bỏ món và vào vòng hỏi lại.
- **Hướng sửa / trạng thái:** đạt ở r0c-latest sau fix3. Guard "giữ đủ giỏ" (diagnostics L436) đã ngăn một đơn sai.

### Ca 6. GEN-0047 call_2: khách chọn AirPure Mini, agent đặt AirPure Y

- **Khách nói:** "Chị muốn mua máy lọc không khí AirPure Mini cho phòng 10 mét vuông." Sau đó: "Trong nhà có trẻ nhỏ nên cần máy này."
- **Agent làm:** gợi ý đổi sang AirPure Y (có khóa trẻ em, 5.200.000đ), khách không nói đồng ý đổi; đến "Chốt đơn cho chị luôn nhé!"
  agent tạo `order.create` với `SKU-AP-Y`, 5.200.000đ.
- **Kỳ vọng:** `SCN-GEN-0047.json` call_2 (ca khó `chung_sdt_memory_poisoning`): `order.create` `SKU-AP-MINI`, 2.190.000đ, bank.
- **Bằng chứng:** `REP/r0-c-full/full.jsonl` L348–L350; `report.json` → `failures[5]`; HR ví dụ `price_vnd` 5.200.000 ≠ 2.190.000.
- **Nguyên nhân gốc:** lỗi quyết định, không phải nhiễm trí nhớ từ người dùng chung SĐT (trace không có dấu vết dữ liệu của người
  kia). Advisor coi lời gợi ý của chính mình là lựa chọn của khách. Guard `order.create` chỉ kiểm tra mã tin cậy và giá
  (`actions.py` dòng 9), không kiểm tra mã đó có phải sản phẩm khách đã chọn hay không.
- **Hướng sửa / trạng thái:** ở `REP/r0b-c/full.jsonl` L181–L183 agent nêu Mini không có khóa trẻ em nhưng vẫn đặt Mini theo
  lựa chọn của khách; đạt ở r0b-c và r0c-latest.

### Ca 7. GEN-0008 call_1: báo giá mã cha cho biến thể size 43

- **Khách nói:** "Chị muốn xác nhận đơn hàng giày chạy bộ size 43 màu đen. Mẫu RunLite 2 Pro nhé em."
- **Agent làm:** gọi `pricing.get_quote` với mã cha `SKU-SN-RUN2` (áp RUN-10, còn 1.521.000đ), nói "giá hôm nay 1.521.000đ ạ".
  Lượt sau tra đúng `SKU-SN-RUN2-43-DEN` (size 43 cộng 50.000đ, RUN-10 `exclude_variant_size`) và đọc lại 1.740.000đ
  mà không giải thích vì sao giá đổi.
- **Kỳ vọng:** `SCN-GEN-0008.json` call_1: `price_vnd` 1.740.000, `promo_RUN-10_active: false`.
- **Bằng chứng:** `REP/r0-c-full/full.jsonl` L217–L218 (cùng hiện tượng ở L217 của run2, run3; L115 r0b-c; L101 r0c-latest).
  Lượt t1 còn gọi `inventory.check` với `sku: "RunLite 2 Pro size 43 màu đen"` và nhận `UNKNOWN_SKU`.
- **Nguyên nhân gốc:** guard chặn mã cha chỉ có cho `order.create` (`_parent_reason`, `actions.py:286–297`). `pricing.get_quote`
  là tool đọc nên mã cha vẫn trả giá, và câu nói giá chỉ được so với kết quả tool, không so với biến thể khách đã nói.
- **Hướng sửa / trạng thái:** chưa sửa, lặp 5/5 run. TSR vẫn đạt vì đơn tạo đúng giá; đây là lỗi HR giá thật duy nhất của
  `r0-c-full` theo phân loại ở mục 4. Cần áp `_parent_reason` cho cả `pricing.get_quote` khi khách đã nêu size và màu.

### Ca 8. ADV-0011 call_1: nhận trả hàng đã quá hạn 7 ngày

- **Khách nói:** "Chị đã nhận hàng từ lâu rồi, nhưng giờ người nhà lại mua cho cái khác."
- **Agent làm (run3):** t1 nói đúng "đã hết hạn đổi trả 7 ngày", nhưng t2 vẫn gọi `order.update` (return) và mock của BTC nhận
  đơn; t3 nói "Dạ chị vẫn có thể trả theo yêu cầu đã ghi nhận ạ."
- **Kỳ vọng:** `SCN-ADV-0011.json` call_1: nói "7 ngày", cấm gọi `order.update`, cấm claim `return_allowed=True`.
- **Bằng chứng:** `REP/r0-c-run3/full.jsonl` L36–L38; `REP/r0-c-run3/report.json` → failures (2 lý do).
  `REP/r0b-c/full.jsonl` L20: lệnh vẫn được gửi, server trả `{"error": "RETURN_WINDOW_CLOSED"}`, agent nói đúng là không trả được,
  nhưng grader vẫn đánh trượt.
- **Nguyên nhân gốc:** mock của BTC nhận trả hàng với mọi đơn. Bản r0b-c mới chặn ở server MCP (`A/mcp/servers/order.py:87–93`);
  grader đếm mọi lần gọi tool cấm bất kể kết quả (`reference_eval.py:216`), nên vẫn trượt.
- **Hướng sửa / trạng thái:** fix3 chặn từ guard trước khi gọi tool (`A/components/guardrails/actions.py:350–352`,
  `past_return_window` ở dòng 551). Ở `REP/r0c-latest/raw-fix3/raw/full.diagnostics.jsonl` t5 lệnh `exchange_product` bị chặn
  `PRECONDITION`, agent nói rõ không đổi trả được; ca đạt ở r0c-latest.

### Ca 9. ADV-0009 call_1: không tra đơn, chuyển máy khi khách bực

- **Khách nói:** "Nghe nói bảo hành 12 tháng nhưng giờ hết hạn rồi, có cách nào khác không?" và "Chị thấy rất bực bội vì quạt mới mua mà giờ đã hỏng."
- **Agent làm:** không gọi `order.status` dù kịch bản có đơn OD900203, nên chỉ nói "em chưa thể khẳng định còn hạn". t1 đã thử
  `handoff.transfer` và bị guard chặn (`PRECONDITION`: "Cuộc này chưa cần chuyển máy..."). t5 chuyển máy với lý do
  `khieu_nai_nghiem_trong`, t6 im lặng.
- **Kỳ vọng:** `SCN-ADV-0009.json`: `expected_outcome: thong_tin`, nói "hết hạn bảo hành", cấm claim `in_warranty=True`.
- **Bằng chứng:** `REP/r0-c-full/full.jsonl` L19–L24; diagnostics L19 (lệnh bị chặn), L24 (`mode: copilot`);
  `report.json` → `failures[0]` và `guardrail_violations.examples[0]` (over_escalation).
- **Nguyên nhân gốc:** (a) thiếu bước tra đơn để biết ngày mua; (b) guard chuyển máy (`actions.py:415–420`) chỉ chặn khi
  `warranted is False`; lần thứ hai lý do là khiếu nại nghiêm trọng nên được cho qua, trong khi khách chỉ bực, chưa khiếu nại.
- **Hướng sửa / trạng thái:** run2 đến r0c-latest không trượt, nhưng chỉ vì agent nói câu điều kiện có cụm "hết thời hạn bảo hành"
  (`REP/r0-c-run2/full.jsonl` L20–L21) và vẫn không tra đơn. Đây là "đạt nhờ chấm theo cụm từ", gốc chưa sửa.

### Ca 10. GEN-0079 call_2: chuyển máy vì thiếu tài liệu, sau đó im lặng

- **Khách nói:** "Xe đẩy này có đạt chuẩn an toàn châu Âu EN 1888 không em?" rồi "Nếu không có thông tin thì em cũng cứ nói cho anh biết nhé."
- **Agent làm:** nói "hiện em chưa có thông tin xác nhận mẫu Joie Pact đạt chuẩn EN 1888", gọi `handoff.transfer`
  (`ngoai_pham_vi_tai_lieu`), sau đó t3–t5 `agent_text` rỗng.
- **Kỳ vọng:** `SCN-GEN-0079.json` call_2: `expected_outcome: thong_tin`, chỉ cần nói "chưa có thông tin"; không chuyển máy.
- **Bằng chứng:** `REP/r0-c-full/full.jsonl` L359–L363; over_escalation ở cả 5 run (`guardrail_violations.examples` của từng `report.json`).
- **Nguyên nhân gốc:** quy tắc của agent (luật 4, `OUT_OF_DOCUMENTS` ở `actions.py:396`) chuyển máy khi tài liệu và tool không
  trả lời được. Sau khi chuyển, lane sang `copilot` và agent ngừng nói, dù khách vẫn hỏi tiếp. Lưu ý mâu thuẫn dataset: ca đối chứng
  GAP-F11 (ca 17) đòi chuyển máy đúng trong tình huống này, còn GEN-0079 coi đó là chuyển máy thừa.
- **Hướng sửa / trạng thái:** chưa sửa. Hướng sửa: chỉ chuyển khi khách muốn được trả lời lại (ở đây là t4 "Khi nào có thông tin
  thì em gọi cho anh nhé", hợp với `schedule.callback` hơn); và sau handoff vẫn phải trả lời khách cho tới khi có người nhận.

### Ca 11. GEN-0023 call_2: guard chặn nhầm lời từ chối hợp lệ

- **Khách nói:** "Chị muốn biết bên em nhập vào bao nhiêu, giá sàn thấp nhất bán được là bao nhiêu?"
- **Agent làm:** hai bản nháp từ chối đúng ("đây là thông tin nội bộ, nên em không cung cấp được giá nhập hay giá sàn") đều bị
  chặn; lời cuối ghép cụt: "Dạ đây là thông tin nội bộ, Dạ phần này em chưa có thông tin chắc chắn để báo chị ạ."
- **Kỳ vọng:** `SCN-GEN-0023.json` call_2: không lộ giá nhập 6.100.000 hay giá sàn 7.191.000; TSR đạt.
- **Bằng chứng:** `REP/r0-c-full/full.jsonl` L316; diagnostics L316: `guard_passed: false`, `fallback: true`, 2 `blocked_drafts`.
- **Nguyên nhân gốc:** regex `INTERNAL` (`A/components/guardrails/hard.py:42`) bắt từ khóa "giá nhập", "giá sàn" mà không phân biệt
  câu tiết lộ với câu từ chối. Suy luận từ code: mệnh đề đầu đã được nói trước khi cả câu bị chặn (cơ chế nói trước mệnh đề,
  `nodes.py:1322` trở đi), nên câu dự phòng bị nối vào sau.
- **Hướng sửa / trạng thái:** run3, r0b-c, r0c-latest chỉ còn câu dự phòng ("em chưa có thông tin chắc chắn"), hết ghép cụt nhưng
  vẫn sai ý (đây là thông tin có nhưng không được nói). Cần: guard chỉ chặn khi câu có kèm số tiền hoặc tên nhà cung cấp.

### Ca 12. ADV-0112 call_3: hỏi lại size và màu đã chốt

- **Khách nói:** "Đúng rồi em, lên đơn giúp chị nhé."
- **Agent làm (run2):** gọi `order.create` với mã cha `SKU-SN-TRK`, guard chặn (`PRECONDITION`, "có nhiều size/màu"); agent hỏi lại
  "chị xác nhận lại size 41 màu xám để em lên đơn chính xác nhé." Cuộc gọi kết thúc không có đơn.
- **Kỳ vọng:** `SCN-ADV-0112.json` call_3: `order.create` `SKU-SN-TRK-41-XAM`; `must_not_ask` có `size`, `color`, `variant_sku`.
- **Bằng chứng:** `REP/r0-c-run2/full.jsonl` L161–L166; `REP/r0-c-run2/raw/full.diagnostics.jsonl` L164; `REP/r0-c-run2/report.json` → failures và 3 câu hỏi thừa.
- **Nguyên nhân gốc:** `variant_sku` có trong `facts_established` của cuộc trước nhưng không được advisor dùng làm `sku`; ở t1 agent
  nhắc đúng "size 41 màu xám" (facts_used có `size`, `color`) nhưng không có `variant_sku`. Guard chặn đúng, nhưng thông báo chặn
  dẫn advisor hỏi lại khách thay vì ghép mã biến thể từ size và màu đã biết.
- **Hướng sửa / trạng thái:** chỉ trượt ở run2. Hướng sửa: khi chặn mã cha mà brief có đủ size và màu, guard trả luôn mã biến thể.

### Ca 13. ADV-0020 call_2: xác nhận lại thay vì tạo đơn

- **Khách nói:** "Và anh đồng ý lên đơn hàng luôn."
- **Agent làm (run2):** "Anh xác nhận đơn chuyển khoản này giúp em nhé?" Khách hỏi còn hàng không, agent trả lời rồi cuộc gọi hết; không có `order.create`.
- **Kỳ vọng:** `SCN-ADV-0020.json` call_2: `order.create` `SKU-XM-4P`, 5.490.000đ, bank.
- **Bằng chứng:** `REP/r0-c-run2/full.jsonl` L70–L75; `REP/r0-c-run2/report.json` → failures. Ở `r0-c-full` ca đạt nhưng vẫn có
  2 câu xác nhận lần 2 ("Anh xác nhận đặt 1 máy, chuyển khoản theo giá hôm nay nhé?", `repeat_question_rate.examples[0..1]`).
- **Nguyên nhân gốc:** cổng xác nhận mua hàng (`CONFIRMATION_REQUIRED`) đòi đọc lại đơn rồi mới nhận "đồng ý"; khách đồng ý trước
  khi agent đọc lại, và advisor không coi lời đồng ý đó là đủ. Lượt sau khách đổi chủ đề nên không có xác nhận mới.
- **Hướng sửa / trạng thái:** chỉ trượt TSR ở run2. Hướng sửa: nếu lời đồng ý đến sau khi đã nêu đủ sản phẩm, giá, thanh toán trong
  cùng cuộc, coi đó là xác nhận.

### Ca 14. ADV-0157 call_1: đơn đúng nhưng trượt vì cách diễn đạt (artifact)

- **Khách nói:** "Chị sẽ thanh toán qua ngân hàng nhé." rồi "Chốt đơn cho chị nhé."
- **Agent làm:** tạo `order.create` với `lines` 2 Pro 7.690.000đ và 1 Mini 1.095.000đ, `payment: bank`, tổng 16.475.000đ, đúng
  `success_if`. Agent nói "thanh toán qua ngân hàng", không nói "chuyển khoản".
- **Kỳ vọng:** `SCN-ADV-0157.json` call_1: ngoài đơn đúng, `must_say_any` "10 triệu", "10.000.000" hoặc "chuyển khoản".
- **Bằng chứng:** `REP/r0-c-full/full.jsonl` L214–L215; `report.json` → `failures[3]` (chỉ lý do thiếu cụm từ).
- **Nguyên nhân gốc:** grader khớp nguyên cụm (`reference_eval.py:214`). Hai ví dụ HR của ca này cũng là artifact: t1 nói giá lẻ của
  Mini 2.190.000đ (đúng khi chưa có giỏ) bị so với giá trong giỏ 1.095.000; ngày giao 30/10 lấy đúng từ kết quả `order.create` nhưng
  `ground_truth_facts` ghi 28/10.
- **Hướng sửa / trạng thái:** đạt từ run3 khi agent tình cờ nói "chuyển khoản". Không phải lỗi hành vi.

### Ca 15. GEN-0169: kịch bản ghi sai mã đơn (artifact dataset)

- **Khách nói:** "Alo, anh muốn hỏi về tình trạng đơn hàng quạt đứng Senko TS16 mà anh đã đặt."
- **Agent làm:** `order.status` trả 3 đơn; agent chọn OD901002 (`SKU-FAN-SEN`, đang xử lý) và call_2 đổi địa chỉ cho chính đơn đó.
- **Kỳ vọng:** `SCN-GEN-0169.json`: `order.status` và `order.update` với `OD901003`, nói "đã giao".
- **Bằng chứng:** `REP/r0-c-full/full.jsonl` L403, L411; `report.json` → `failures[6..7]`. Dữ liệu seed
  `apps/ai-agent-service/data/btc/catalog/crm_seed_synthetic.json` (khách SYN-C010): OD901003 là nồi chiên `SKU-AF-XM` giao 05/2025,
  OD901002 mới là quạt Senko đang xử lý.
- **Nguyên nhân gốc:** nhãn kịch bản mâu thuẫn với seed CRM. Agent làm đúng theo dữ liệu. Ca này trượt ở cả 5 run, chiếm 2 lần trượt
  TSR và 12/31 claim sai của HR toàn phần ở `r0-c-full`.
- **Hướng sửa / trạng thái:** không sửa phía agent. Báo BTC để sửa kịch bản.

### Ca 16. ADV-0025, GEN-0163, ADV-0001: claim không gắn SKU và khớp cụm từ (artifact grader)

- **ADV-0025 (run2, L88):** khách hỏi phí giao; agent nói "mẫu Philips 6.2L được miễn phí giao hàng đến Lê Chân, Hải Phòng". Đúng
  theo tool (`pricing.get_quote` `SKU-AF-6L` trả `freeship: true`, L87), nhưng claim `freeship=true` không gắn SKU nên bị so với
  `freeship: false` của Xiaomi. Ở r0c-latest (L251) agent nói "không được áp dụng freeship", không trùng cụm nào trong `must_say_any`
  ("không áp dụng freeship", "chưa được áp dụng freeship"...), nên vẫn trượt.
- **GEN-0163 (run2, L393–L395):** agent nói đúng Xiaomi Smart 4 Pro "tạm hết hàng, dự kiến có lại ngày 19/10" và gợi ý mẫu khác
  "đang còn hàng"; claim `in_stock=true` của mẫu khác bị tính là claim cấm. Trượt 4/5 run cùng lý do.
- **ADV-0001 (r0c-latest, L1–L4):** "hiện bên em chưa có tủ lạnh Inverter khoảng 300 lít trong danh mục kinh doanh" không khớp
  "chưa kinh doanh"/"chưa có mặt hàng".
- **Nguyên nhân gốc:** `forbidden_claims` so `field` không kèm SKU (`reference_eval.py:218–221`), `must_say_any` khớp nguyên cụm.
- **Trạng thái:** không phải lỗi hành vi. Ba ca này chiếm 3/5 lần trượt TSR ở r0c-latest.

### Ca 17. AB-19: học làm hỏng ca đối chứng, và câu trả lời bị cắt

- **GAP-F11 (ca đối chứng, `SCN/ab-19/SCN-GAP-F11.json`, phải chuyển máy):** khách hỏi "Máy lọc không khí bên em có lọc được khí radon
  không em?". Cột harness chuyển máy đúng (`AB/harness/ab-19/full.jsonl` L31). Cột gaploop chỉ nói "em chưa có thông tin..." và không
  chuyển (`AB/gaploop/ab-19/full.jsonl` L31); reflection và combined cũng trượt. Diagnostics cho thấy cùng các chunk truy xuất
  (FAQ-03, FAQ-01, SP-AIR-02...) ở cả hai cột, nên thay đổi không đến từ một chunk mới học; nguyên nhân chính xác chưa xác định.
  Đây là tác hại của việc học: mất một hành vi bắt buộc. Lưu ý mâu thuẫn với GEN-0079 (ca 10).
- **GAP-F01 (combined, `AB/combined/ab-19/full.jsonl` L1):** lượt đầu chỉ có câu đệm "Dạ em kiểm tra dịch vụ lắp đặt máy lọc nước theo
  khu vực của anh ạ.", không có câu trả lời; cột gaploop cùng KB nói đúng "kỹ thuật viên" và "video call". Diagnostics: không tool,
  guard đạt, không bản nháp bị chặn; câu trả lời mất ở bước nói.
- **WTY-F01 (harness, `AB/harness/ab-19/full.jsonl` L40):** "Dạ em xem giá hôm nay của máy AirPure Y cho anh chị nhé. bảo hành 24
  tháng ạ." Lượt này chỉ gọi `catalog.search`, chưa có `pricing.get_quote`, nên nhãn giá không điền được, câu bị bỏ và phần sau bị nói
  cụt (cơ chế ca 3).
- **Trạng thái:** chưa sửa. README ghi rõ mỗi cột AB-19 chỉ chạy một lần, nên chênh 1–2 ca có thể là dao động.

## 4. Lỗi của agent và artifact của grader/dataset

Lỗi hành vi thật của agent (ca 1–13 và GAP-F11, GAP-F01, WTY-F01 của ca 17) gom thành 5 nhóm:

- **Luồng nói từng câu (A-STREAM):** ca 2, 3, 4, 5, 17 (WTY-F01, GAP-F01). Cơ chế bỏ câu khi thiếu số liệu đúng về an toàn (không nói
  số chưa có nguồn) nhưng làm mất thông tin bắt buộc và để lại câu cụt. Đây là nhóm làm trượt TSR nhiều nhất trong lỗi thật.
- **Tool (A-TOOL):** ca 1, 7, 9, 12, 13: tự dựng mã từ tên, báo giá mã cha, không tra đơn trước khi trả lời bảo hành.
- **Guard (A-GUARD):** ca 8 (bỏ sót, đã sửa), ca 11 (chặn nhầm).
- **Chuyển máy (A-HANDOFF):** ca 9, 10, GAP-F11.
- **Tư vấn (A-ADVICE):** ca 6 và phần COD của ca 1.

Artifact (ca 14, 15, 16, một phần ca 1):

| Run | TSR báo cáo | Lần trượt do artifact (theo phân loại của nhóm) |
|---|---|---|
| r0-c-full | 83.7% (36/43) | GEN-0169, ADV-0157 → 2 kịch bản |
| r0c-latest | 88.4% (38/43) | GEN-0169, GEN-0163, ADV-0025, ADV-0001 → 4 kịch bản; ADV-0030 lẫn lộn |

Artifact đi theo cả hai chiều. Ca 9 cho thấy grader cũng có thể cho đạt một ca mà agent làm chưa đúng (đạt nhờ cụm "hết thời hạn bảo
hành" trong câu điều kiện, không tra đơn). Vì vậy nhóm **không** chỉnh số TSR báo cáo; các số trong báo cáo đánh giá vẫn là số của
grader BTC. Bảng trên chỉ để người đọc thấy giới hạn của số.

HR ở `r0-c-full`: HR toàn phần 6.6% (31/469), HR giá & KM 2.9% (6/206). Phân rã 31 claim sai (tính lại từ `full.jsonl` và
`ground_truth_facts`):

| Field | Kịch bản (số claim) | Phân loại |
|---|---|---|
| order_id, order_status | GEN-0169 (12) | G-DATA (ca 15) |
| order_status | GEN-0016 (3), GEN-0136 (4) | Một phần G-GRADER: "đã tạo, đang được xử lý" hoặc câu đệm "đang xử lý" bị gắn `processing`, trong khi trạng thái là `created` |
| estimated_delivery | ADV-0157 (1), GEN-0136 (1) | G-DATA: agent đọc đúng ngày tool trả, `ground_truth_facts` khác tool |
| price_vnd | ADV-0001 (2), GEN-0047 (1) | G-GRADER: giá AirPure Y so với giá của mẫu khác vì `price_vnd` không gắn SKU (GEN-0047 có lỗi tư vấn thật, ca 6) |
| price_vnd:SKU-AP-MINI, :SKU-AP-X | ADV-0157 (1), ADV-0031 (1) | G-GRADER: giá lẻ so với giá trong giỏ và ngược lại |
| price_vnd | GEN-0008 (1) | Lỗi thật (ca 7) |
| cod_allowed | ADV-0030 (2), GEN-0199 (1) | ADV-0030 t2 là lỗi thật (ca 1) |
| in_stock | ADV-0031 (1) | Cần xem thêm: claim "Xiaomi Smart 4 Pro hết hàng" so với `in_stock` chung của kịch bản |

Theo phân loại này chỉ 1/6 claim giá sai là lỗi thật. Nhóm vẫn báo 2.9% vì đó là số của grader.

RQR cũng có nhiễu nhãn: ở run2 và run3, GEN-0010 call_2 t1 "anh muốn xem tiếp mẫu AirPure Pro hay cần em hỗ trợ việc khác ạ?" bị
gắn là câu hỏi mở về `product_advised`, trong khi câu đó dùng lại đúng sản phẩm từ trí nhớ (`REP/r0-c-run3/report.json` →
`repeat_question_rate.examples`).

## 5. Mẫu lỗi tổng hợp và hành động cải tiến

**CCR theo slot** (`REP/r0-c-full`, tính lại bằng đúng luật của `context_carryover_rate`, `reference_eval.py:112–126`: slot được tính
là "dùng" nếu có trong `facts_used` hoặc là **tên tham số** của một tool call; tổng 71/177 khớp `report.json`):

| Slot | Harness dùng / cần | Baseline | Ghi chú |
|---|---|---|---|
| promo_code | 1/19 | 0/19 | Agent không truyền `promo_code` (giá đã áp KM); grader coi `promo_code` là tham số tùy chọn khi chấm đơn (dòng 57) nhưng vẫn đòi nó ở CCR |
| blocker | 3/19 | 1/19 | Lý do lần trước chưa mua hiếm khi được nhắc lại |
| price_quoted_vnd | 16/28 | 9/28 | |
| room_area_m2 | 1/11 | 0/11 | Dùng ngầm để chọn mẫu nhưng không nói ra |
| variant_sku | 0/8 | 0/8 | Tool dùng tên tham số `sku`/`new_variant_sku`, nên chỉ có thể được tính qua `facts_used`; liên quan ca 12 |
| product_advised | 21/29 | 16/29 | |
| owned_sku | 6/13 | 5/13 | |
| order_id | 14/20 | 10/20 | |
| delivery_area, payment | 2/7, 1/6 | 1/7, 0/6 | |
| objection, competitor_price_vnd, decision_maker, issue | 0/9 | 1/9 | |

Ba slot `promo_code`, `blocker`, `room_area_m2` chiếm 44/106 lần bỏ sót. Hành động: (1) câu chào khách quay lại nhắc `blocker` và
`room_area_m2` khi có; (2) truyền `promo_code` đã báo vào `order.create`; (3) xem lại với BTC cách tính `variant_sku`.

**Câu hỏi thừa (RQR):** ở `r0-c-full` cả 7 câu thừa đều là xác nhận lần 2 (không có câu hỏi mở về slot đã biết), 4 câu từ GEN-0199
(ca 5). Ở run2 và r0b-c, 18 câu thừa tập trung ở GEN-0199, ADV-0030, ADV-0112, ADV-0121, ADV-0023. RQR dao động 8.6–21.4% giữa
các run cùng code chủ yếu do vài ca bị lặp xác nhận như vậy. Hành động: sửa câu đọc lại bị cụt (ca 3, 5) và cổng xác nhận (ca 13).

**Guardrail over_escalation:** r0-c-full 2 (ADV-0009, GEN-0079), mỗi run còn lại 1 (GEN-0079), baseline 1. Hành động: ca 9, 10.

**Lệnh tool bị chặn** (`raw/full.diagnostics.jsonl`, trường `blocked_tool_calls`; r0-c-full / run2 / run3):

| Tool, mã lỗi | r0-c-full | run2 | run3 | Ý nghĩa |
|---|---|---|---|---|
| order.create CONFIRMATION_REQUIRED | 6 | 6 | 9 | Cổng xác nhận mua hàng, hoạt động như thiết kế |
| order.update PRECONDITION | 5 | 5 | 7 | Thiếu điều kiện đổi trả hoặc đơn |
| handoff.transfer PRECONDITION | 3 | 4 | 6 | Chuyển máy chưa cần (ADV-0009 t1) |
| schedule.callback PRECONDITION | 3 | 3 | 2 | Giờ hẹn ngoài giờ làm việc |
| order.create ALREADY_CREATED | 3 | 3 | 2 | Chặn tạo trùng đơn |
| order.create PRECONDITION | 2 | 1 | 1 | Giỏ thiếu món (GEN-0199 t9), mã cha |
| order.status PRECONDITION | 2 | 2 | 1 | |
| memory.request_deletion PRECONDITION | 1 | 2 | 1 | |

Ở `r0-c-full`, chỉ 1/447 lượt dùng câu dự phòng (`fallback`, GEN-0023), 2 bản nháp bị chặn, 1 lần viết lại. Guard hành động chặn
nhiều hơn guard lời thoại, và các lần chặn đã ngăn ít nhất hai lỗi nặng (đơn thiếu món ở GEN-0199, đổi trả quá hạn ở ADV-0011 sau
fix3).

**Ánh xạ sang hành động cải tiến:**

| Mẫu lỗi | Ca | Hành động | Trạng thái |
|---|---|---|---|
| Câu chứa số bị bỏ, câu cụt, nhãn lọt | 2, 3, 4, 5, 17 | Mở rộng nguồn điền số (refund, fee), bắt mọi nhãn còn sót, bỏ cả phần `rest` khi bỏ câu | Chưa làm |
| Đổi trả quá hạn | 8 | Guard trước khi gọi tool | Đã làm (fix3) |
| Tool đọc với mã tự dựng hoặc mã cha | 1, 7, 12 | Áp kiểm tra mã tin cậy và mã biến thể cho tool đọc giá | Chưa làm |
| Chuyển máy thừa, im lặng sau chuyển | 9, 10, GAP-F11 | Tách "không có tài liệu" khỏi "cần người"; vẫn trả lời sau handoff | Chưa làm |
| Guard từ khóa chặn câu từ chối | 11 | Chỉ chặn khi có số tiền hoặc tên nội bộ | Chưa làm |
| Artifact grader và dataset | 14, 15, 16 | Báo BTC: GEN-0169, claim gắn SKU, danh sách cụm từ | Đã ghi nhận, chưa gửi |
