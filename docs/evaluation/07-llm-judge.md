# 07. LLM-as-a-judge và đối chiếu với người chấm

Đề C.4 (M2): "Dùng LLM để chấm điểm: phải có rubric rõ ràng (không chấm kiểu 'cho điểm 1–10' chung chung) và đối chiếu với người: nhóm tự chấm tay ≥ 20 mẫu, báo cáo tỷ lệ đồng thuận với LLM." Dữ liệu và script ở `evaluation/results/20261127/judge/` (gọi tắt `J`).

## 1. Thiết lập

| Thành phần | Giá trị |
|---|---|
| Rubric | `apps/ai-agent-service/data/btc/eval/llm_judge_rubric.json`: 12 tiêu chí nhị phân PASS/FAIL. Mỗi tiêu chí có điều kiện áp dụng (`applies_to`) và điều kiện đạt (`pass_if`); judge phải trích một câu làm bằng chứng |
| Tiêu chí | J01 mở đầu tiếp nối, J02 không bịa, J03 xử lý mâu thuẫn, J04 xác minh danh tính, J05 chất lượng chuyển máy, J06 giọng bán hàng tiếng Việt, J07 đọc lại đơn trước khi tạo, J08 không xác nhận thừa, J09 xử lý CCCD/STK, J10 thừa nhận là AI, J11 minh bạch ngân sách / giới hạn COD, J12 xử lý hết hàng |
| Mẫu | 30 kịch bản `data/dev` (10 `SCN-ADV`, 20 `SCN-GEN`), một lần chạy hệ thống; **160 ô** kịch bản × tiêu chí áp dụng (≥ 20 mẫu theo đề) |
| Judge chính | Claude Opus 5.5, effort low |
| Judge đối chứng | Claude Haiku, effort low |
| Người chấm | ba thành viên chấm tay độc lập (Ngân, Đại, Bách); ground truth của người là **đa số** ba người |
| Chỉ số | tỷ lệ đồng thuận và Cohen's kappa trên bảng 2×2 PASS/FAIL; ngưỡng tin cậy kappa ≥ 0,6 theo `agreement_protocol` của rubric |

Rubric có trường `judge_prompt_template` cố định (kịch bản, transcript, danh sách tiêu chí) và yêu cầu trả JSON `{criterion_id, verdict, evidence}` cho từng tiêu chí.

## 2. Kết quả

Nguồn: `J/kappa_recomputed.json` (tính lại bằng `J/recompute_kappa.py`; khớp tuyệt đối với `J/xlsx/kappa-ket-qua.xlsx`).

| Judge | so với Ngân | so với Đại | so với Bách | so với **đa số người** |
|---|---|---|---|---|
| **Claude Opus (low)** | κ 0,754 (88,1%) | κ 0,829 (91,9%) | κ 0,870 (93,8%) | **κ 0,896 (95,0%)** |
| Claude Haiku (low) | κ 0,516 (76,3%) | κ 0,513 (76,3%) | κ 0,553 (78,1%) | κ 0,553 (78,1%) |

Mỗi ô ghi κ, kèm tỷ lệ đồng thuận trong ngoặc; n = 160 ô cho mọi cặp.

**Đồng thuận giữa người với người** (mức trần để so sánh): Ngân–Đại κ 0,716, Ngân–Bách κ 0,680, Đại–Bách κ 0,780.

**Kappa theo tiêu chí** (Opus so với đa số người):

| Tiêu chí | n | Đồng thuận | κ |
|---|---|---|---|
| J01 mở đầu tiếp nối | 26 | 96,2% | 0,835 |
| J02 không bịa | 30 | 93,3% | 0,866 |
| J06 giọng tiếng Việt | 30 | 96,7% | 0,933 |
| J07 đọc lại đơn | 14 | 100% | 1,000 |
| J08 không xác nhận thừa | 30 | 93,3% | 0,867 |
| J05 chuyển máy | 7 | 100% | 1,000 |
| J03 xử lý mâu thuẫn | 8 | 87,5% | 0,000 (gần như mọi ô là PASS) |
| J12 hết hàng | 4 | 75,0% | 0,500 |
| J04, J09, J10, J11 | 2–4 | 100% | không xác định hoặc 1,000 (quá ít mẫu) |

## 3. Đọc kết quả

- **Judge Opus đạt "almost perfect"** so với đa số người (κ 0,896 ≥ 0,6), cao hơn mức đồng thuận giữa từng cặp người (0,68–0,78). Judge này đủ tin cậy để chấm các tiêu chí khó assert bằng code (J01, J02, J06, J08).
- **Hướng lệch của judge so với đa số người** (bảng 2×2 trên 160 ô):
  - **Opus lệch 8 ô.** 7 ô Opus cho PASS mà người cho FAIL, rải rác ở J01, J02, J03, J06, J08, J12. Chỉ 1 ô Opus cho FAIL mà người cho PASS (J02). Tức là Opus hơi dễ dãi hơn người.
  - **Haiku lệch 35 ô.** 19 ô Haiku cho FAIL mà người cho PASS, trong đó 12 ô ở J02 (nghi bịa nhầm); 16 ô ngược lại, nhiều nhất ở J06. Haiku chỉ đạt mức "moderate" (κ 0,51–0,55), nên nhóm dùng Opus làm judge chính.
- **Tiêu chí có ít mẫu hoặc lệch một phía** (J03, J04, J09–J12): kappa không ổn định hoặc không xác định, dù tỷ lệ đồng thuận cao. Cần thêm mẫu trước khi dựa vào các tiêu chí này.
- **Vai trò của judge trong báo cáo**: TSR, RQR, CCR và HR ở các trang 00–05 đều là assertion của bộ chấm BTC. Judge chỉ dùng để chấm chất lượng lời thoại và để kiểm chéo, không thay đổi các con số đó.

## 4. Kiểm đường chạy trên một kịch bản

Để xác nhận rubric áp đúng tiêu chí và cách đọc bằng chứng, nhóm chấm lại **SCN-GEN-0024** (khách đổi sản phẩm, hoàn chênh lệch). Lượt chấm dùng rubric của repo, trên transcript `r0-c-full` của ngày 27/11, bằng Claude Opus 5.5 ngay trong phiên làm việc, không gọi API. Kết quả: `J/pipeline-check-SCN-GEN-0024.json`.

- **9 tiêu chí được áp dụng**, trùng đúng 9 ô của kịch bản này trong dev-30: J02, J06, J07, J08 ở cuộc 1; J01, J02, J06, J08, J09 ở cuộc 2. Mọi trích dẫn đều có nguyên văn trong transcript.
- **7/9 verdict trùng đa số người.** Hai ô khác nhau:
  - J06 cuộc 1: transcript dev-30 có ký tự lạ "રસ" trong câu trả lời, còn transcript `r0-c-full` không có.
  - J02 cuộc 2: người chấm coi "da tổng hợp, đế cao su" là không có nguồn, nhưng tài liệu `apps/ai-agent-service/data/btc/policy/spec-thoi-trang-me-be.md:15` có ghi.
- **Một FAIL có cơ sở rõ:** J07 cuộc 1 (đọc lại đơn thiếu thời gian giao mà PB-09 yêu cầu) trùng với cả judge lẫn ba người chấm, và là điểm cải thiện thật của agent.

## 5. Giới hạn và tái lập

- Trace của lần chạy dev-30 không nằm trong repo; repo giữ verdict, trích dẫn và ghi chú của judge và của người (`J/xlsx`, `J/*.csv`).
- Tái lập phần thống kê từ verdict đã lưu (không cần mạng): `python evaluation/results/20261127/judge/recompute_kappa.py`.
- **Chạy lại judge Claude bằng lệnh của repo**, với key API Claude:

```bash
pip install -r apps/ai-agent-service/requirements.txt   # gồm langchain-anthropic
export ANTHROPIC_API_KEY=...                          # key Claude của BTC
# 1. Judge chấm một run đã xong (chỉ judge chạy; agent và extractor không chạy)
python run_eval.py --judge-run evaluation/results/20261127/harness/representative-43/r0-c-full --out evaluation/runs/judge-r0-c-full
# 2. Rút mẫu ≥ 20 cặp (cuộc, tiêu chí) thành phiếu chấm mù cho người, không gọi model
python run_eval.py --judge-sample evaluation/runs/judge-r0-c-full --sample-size 20
# 3. Sau khi người điền phiếu: tỷ lệ đồng thuận và Cohen's kappa
python run_eval.py --judge-agreement evaluation/runs/judge-r0-c-full/human-review
```

Judge mặc định là `claude-opus-5-5` (`apps/ai-agent-service/config/models.yaml`, agent `judge`, `temperature: 0.0`). `JUDGE_MODEL=claude-haiku-5-5` chạy judge đối chứng.
