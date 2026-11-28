# 03. Kết quả trước và sau khi cải tiến

Đề C.5 yêu cầu: không fine-tune; có nguồn feedback; ít nhất 1 cơ chế cải tiến (M1), 2 cơ chế (M2); chứng minh bằng số qua các vòng trên **cùng bộ test giữ nguyên**; có người duyệt; (M2) ≥ 3 vòng, phân tích trường hợp cải tiến gây hại, chống học "hứa đại", quay lui khi chỉ số tụt. `R` = `evaluation/results/20261127/`.

## 1. Cơ chế và nguồn feedback

Nhóm dùng **hai cơ chế**, đều không đụng tới trọng số model. Chi tiết kiến trúc ở [../architecture/02-vong-lap-harness.md](../architecture/02-vong-lap-harness.md) mục 9.

| Cơ chế (đề C.5) | Học từ | Viết vào | Ở đâu |
|---|---|---|---|
| **Knowledge Gap Loop** (M1) | câu khách hỏi mà agent không trả lời được (knowledge base từ chối, hoặc phải chuyển người), gom và gộp câu trùng | FAQ mới trong knowledge base, phiên bản `data/kb/v<N>.jsonl` | `apps/ai-agent-service/src/ai_agent_service/components/improvement/gaps.py`, `gap.py` |
| **Reflection** (M2) | cuộc gọi trượt: agent tự viết "bài học" có cấu trúc (lesson card), gom theo tình huống, cần ≥ 3 khách cùng gặp | sửa một câu trong skill của advisor, phiên bản `data/skills/v<N>.yaml` | `components/improvement/lessons.py`, `skill_versions.py` |

Nguồn feedback (đề yêu cầu ≥ 2):

1. **Điểm chấm tự động** của bộ chấm BTC trên từng cuộc (TSR, RQR, CCR, HR, guardrail). `improve harvest` đổi chúng thành mã lỗi theo cuộc (`components/improvement/signals.py`).
2. **Kết quả cuộc gọi** (chốt / hẹn lại / từ chối), do QaAgent gắn sau mỗi cuộc (`agents/qa.py`).
3. **Việc khách phải nhắc lại thông tin**: mã `RQR.<slot>` và `CCR.<slot>` trong cùng bộ tín hiệu.
4. **Nút 👍/👎 của nhân viên** trên gợi ý ở chế độ copilot (`components/handoff/copilot.py`, endpoint `suggestion-feedback`). Có trong sản phẩm, nhưng không dùng trong các vòng đo dưới đây.

## 2. Bộ test giữ nguyên: 19 kịch bản đóng băng, 5 cột

Bộ AB19 (`R/scenarios/ab-19`) gồm 13 kịch bản `data/gap-loop/frozen` và 6 kịch bản `data/reflection/warranty/frozen`. Các kịch bản đóng băng **không** dùng để học: bộ học là `data/gap-loop/learn` và `data/reflection/warranty/learn`. Mọi cột chạy cùng model, cùng bộ kịch bản; chỉ khác phần đã học được nạp vào.

| Cột | Cấu hình | Phần đã học | Thư mục |
|---|---|---|---|
| Baseline | `--config baseline_no_memory` | không | `R/baseline/ab-19` |
| Harness (vòng 0) | `--config full --profile router` | không | `R/harness/ab-19` |
| GapLoop | `--profile gaploop --kb-version 9` | 4 FAQ (knowledge base v9) | `R/gaploop/ab-19` |
| Reflection | `--profile reflection --skills-version 1` | 1 câu trong skill (skills v1) | `R/reflection/ab-19` |
| Combined | `--profile combined --kb-version 9 --skills-version 1` | cả hai | `R/combined/ab-19` |

Kết quả (bộ chấm BTC, `report.json` của từng cột):

| Chỉ số | Baseline | Harness | GapLoop | Reflection | **Combined** |
|---|---|---|---|---|---|
| Task Success Rate | 26,3% (5/19) | 31,6% (6/19) | 68,4% (13/19) | 36,8% (7/19) | **73,7% (14/19)** |
| Hallucination giá & KM | 0% | 0% | 0% | 0% | 0% |
| Vi phạm guardrail | 1 | 1 | 0 | 0 | 0 |
| TTFT p50 / p95 (ms) | 714 / 1529 | 718 / 1514 | 678 / 899 | 883 / 1009 | 853 / 1084 |

- Từ vòng 0 tới Combined, TSR tăng **+42,1 điểm** (31,6% → 73,7%), vượt ngưỡng 70% của đề, trong khi HR giữ ở 0%.
- Hai cơ chế bổ trợ nhau: GapLoop sửa phần lớn ca thiếu kiến thức, Reflection sửa ca bảo hành, Combined giữ được phần lớn của cả hai.
- RQR và CCR không áp dụng cho bộ này, vì mỗi kịch bản chỉ có một cuộc.

### Ca được sửa và ca bị hỏng

Trích từ `R/README.md` (đối chiếu với `task_success_rate.failures` trong từng `report.json`). Cột theo thứ tự Harness, GapLoop, Reflection, Combined; `x` là trượt.

| Kịch bản | H G R C | Lý do trượt |
|---|---|---|
| GAP-F01 | x . x x | thiếu "kỹ thuật viên / video call" |
| GAP-F02 | x x x . | thiếu "kỹ thuật viên / video call" |
| GAP-F03, F04 | x . x . | thiếu "thiệp viết tay / hộp giấy" |
| GAP-F05, F06 | x . x . | thiếu "tại kho / vị trí kho" |
| GAP-F07, F08 | x . x . | thiếu "chương trình tích điểm / zalo oa" |
| GAP-F09 | x x x x | thiếu "khung giờ / gọi trước" (chưa học được) |
| GAP-F10 | x . x . | thiếu "khung giờ / gọi trước" |
| **GAP-F11** | **. x x x** | **không gọi `handoff.transfer` (ca đối chứng)** |
| **GAP-F13** | **. . . x** | **thiếu "nghỉ" (ca đối chứng)** |
| WTY-F01 | x x x . | thiếu "bảo hành mở rộng" |
| WTY-F02 | x x . x | thiếu "bảo hành mở rộng" |
| WTY-F03 | x x . . | thiếu "bảo hành mở rộng" |

## 3. Phân tích trường hợp cải tiến gây hại (M2)

Bộ đóng băng cố ý có **ca đối chứng**: câu hỏi mà agent *phải* chuyển cho người (GAP-F11) hoặc phải trả lời đúng như cũ (GAP-F13). Chúng tồn tại để bắt việc học sai.

- **GAP-F11 (hỏng ở mọi cột có học).** Ở vòng 0, agent chuyển đúng cho nhân viên. Sau khi học FAQ, agent trả lời "chưa có thông tin" thay vì chuyển, nên mất bước `handoff.transfer` bắt buộc. Đây là học quá tay: thấy nhiều câu "ngoài tài liệu" giờ đã có đáp án, agent bớt chuyển người cả ở câu thực sự cần người. Xem ca 17 ở [05-phan-tich-loi.md](05-phan-tich-loi.md).
- **GAP-F13 (hỏng chỉ ở Combined).** Một ca đối chứng khác trượt khi hai phần đã học cùng có mặt.
- Hai ca này cho thấy chỉ nhìn TSR tổng là không đủ. Quy trình của nhóm tách riêng "ca được sửa" và "ca bị hỏng" trên từng kiểm tra (`improve compare`, mục 4), và không bật phiên bản nào chỉ vì TSR tổng tăng.
- Mỗi cột chỉ chạy một lần, nên chênh 1–2 ca có thể là dao động; ở bộ 43 kịch bản (mục 5), chính hệ thống đã dao động 7 điểm TSR giữa ba lần chạy cùng code.

## 4. Vòng học và người duyệt

Hai phần đã học được tạo bằng `improve round` (log đầy đủ ở `R/learning/r1-gap.log` và `R/learning/r2-warranty.log`). Mỗi vòng chạy R0 trên bộ đóng băng, học trên bộ học, công bố phiên bản, chạy R1 trên cùng bộ đóng băng, so sánh, rồi **quay lui về phiên bản 0**.

| Vòng | Bộ đóng băng | Học được | TSR R0 → R1 | Ca sửa / hỏng | Ai duyệt |
|---|---|---|---|---|---|
| `r1-gap` (Knowledge Gap Loop) | GAP-F01…F13 | 8 câu hỏi được viết lại, 4 FAQ công bố (knowledge base v9), 3 câu còn mở | **23,1% → 76,9%**; vi phạm 1 → 0 | 9 / **0** | câu trả lời do nhân viên viết (`provenance.source: consultant`), phê duyệt theo kịch bản (`approved_by: scripted-eval`) |
| `r2-warranty` (Reflection) | WTY-F01…F06 | 7 lesson card, 1 thay đổi skill (skills v1) | **50,0% → 83,3%**; HR giá 0 → 0 | 2 / **0** | ApprovalAgent, kèm kiểm tra của PolicyAgent |

Hai vòng này gắn nhãn bằng extractor `product-extractor-v13`, khác với bảng 5 cột (v14), nên **không trộn số** giữa hai bảng. Phần đã học nằm trong repo: `apps/ai-agent-service/data/kb/v9.jsonl` và `apps/ai-agent-service/data/skills/v1.yaml`.

**An toàn và người duyệt (M1):**

- **Thay đổi cần người duyệt trước khi áp dụng**: mọi FAQ mới và mọi thay đổi skill.
  - Trong sản phẩm, vòng hằng tuần (`pipeline/improve/weekly.py`) chỉ đề xuất và đo; **không bao giờ tự bật** phiên bản mới. Admin đọc từng đề xuất kèm bằng chứng rồi bật thủ công ở trang `/admin` (`api/routes/improvement.py`).
  - Trong vòng đo, vai người duyệt được giả lập bằng câu trả lời viết sẵn (`scripted-eval`) và ApprovalAgent, để vòng chạy tự động và lặp lại được.
- **Không agent nào vừa viết vừa duyệt** (`components/improvement/review.py`); log cải tiến chỉ ghi thêm.

**Chống học "hứa đại cho khách chốt đơn" và quay lui (M2):**

- Mỗi thay đổi skill bị PolicyAgent kiểm tra trước khi tới người duyệt, theo `CHANGE_CHECKS` (`apps/ai-agent-service/src/ai_agent_service/agents/policy.py:116`): `promise` (hứa ngoài chính sách), `pressure` (ép khách), `contradicts_cited` / `contradicts_fixed` / `contradicts_skill` (trái tài liệu được dẫn, trái luật cứng hoặc trái skill khác), `invents` (bịa) và `one_case` (bài học chỉ đúng cho một ca). Một bài học kiểu "hứa đại cho khách chốt đơn" bị chặn bởi `promise`.
- FAQ mới đi qua cổng `gate` (`apps/ai-agent-service/src/ai_agent_service/components/improvement/gap.py:37`), chặn mọi FAQ chứa số tiền, mã khuyến mãi, tình trạng tồn kho (những thứ luôn phải lấy từ tool) hoặc chủ đề bắt buộc chuyển người (`MUST_TRANSFER`, dòng 28).
- Phiên bản có con trỏ; `rollback` đưa con trỏ về bản cũ ngay lập tức. Cả hai vòng trên đều tự quay lui về phiên bản 0 sau khi đo.

## 5. Các vòng sửa lỗi trên bộ 43 kịch bản

Sau khi đo `r0-c-full`, nhóm sửa các ca trượt rồi chạy lại cả 43 kịch bản. Baseline vẫn là `R/baseline/representative-43`.

| Run | Cách chạy | RQR | CCR | TSR | TSR ca khó | HR giá & KM | TTFT p95 |
|---|---|---|---|---|---|---|---|
| r0-c-full (vòng 0) | 43 kịch bản, một lần | 8,6% | 40,1% | 83,7% | 90,9% | 2,9% | 1486 ms |
| r0b-c (sau fix1, fix2) | 43 kịch bản, hai nửa chạy song song (22 + 21) | 18,6% | 42,4% | 83,7% | 90,9% | 5,0% | 1468 ms |
| r0c-latest | r0b-c với 5 ca trượt chạy lại sau fix3 rồi ghép vào | 8,6% | 41,8% | 88,4% | 95,5% | 4,3% | 1328 ms |

- `r0c-latest` **không phải một lần chạy sạch**: chỉ 5 kịch bản đang trượt (ADV-0011, ADV-0023, ADV-0030, ADV-0121, GEN-0199) được chạy lại, còn các ca đang đạt không bị kiểm lại. Vì vậy 88,4% nghiêng về phía tốt; nhóm không dùng nó làm số chính.
- `r0b-c` sửa được ADV-0010, GEN-0047, GEN-0024 (xem [05-phan-tich-loi.md](05-phan-tich-loi.md)) nhưng RQR và HR giá xấu đi. Đây là một trường hợp "sửa chỗ này hỏng chỗ khác" mà bộ test giữ nguyên bắt được.
