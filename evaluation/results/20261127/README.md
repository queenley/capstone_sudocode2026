# runs-20261127

Các run ngày 27/11/2026, xếp theo cột của bảng cải tiến. Mỗi thư mục có:

- `full.jsonl` hoặc `baseline.jsonl`: trace đã gắn nhãn lại bằng extractor v14, là file đem chấm
- `report.json`, `report.txt`: kết quả `reference_eval.py` của BTC, so với baseline cùng bộ kịch bản
- `relabel.log`: log bước gắn nhãn lại
- `raw/`: file gốc của lần chạy (trace trước khi gắn nhãn lại, manifest, diagnostics, run.log, usage, log MCP)

| Thư mục | Nội dung |
|---|---|
| `scenarios/ab-19`, `scenarios/representative-43` | hai bộ kịch bản |
| `baseline/ab-19`, `baseline/representative-43` | `--config baseline_no_memory` |
| `harness/ab-19` | `--config full --profile router` |
| `harness/representative-43/r0-c-full`, `r0-c-run2`, `r0-c-run3` | harness, 3 lần chạy cùng code |
| `harness/representative-43/r0b-c` | ghép `raw-r0b-c-a` (22 kịch bản) và `raw-r0b-c-b` (21 kịch bản) |
| `harness/representative-43/r0c-latest` | r0b-c với 5 ca trượt chạy lại (`raw-fix3`); không phải một lần chạy sạch |
| `gaploop/ab-19` | `--profile gaploop --kb-version 9` |
| `reflection/ab-19` | `--profile reflection --skills-version 1` |
| `combined/ab-19` | `--profile combined --kb-version 9 --skills-version 1` |

Chấm lại một cột:

```bash
python eval/reference_eval.py --scenarios scenarios/ab-19 --trace combined/ab-19/full.jsonl --baseline baseline/ab-19/baseline.jsonl
```

---

Mọi số dưới đây chấm lại offline ngày 28/11 bằng `apps/ai-agent-service/data/btc/eval/reference_eval.py`, không gọi model.
Trace đã gắn nhãn lại bằng extractor `product-extractor-v14` (thư mục `v14/`). Code: commit `48fb89f6` có sửa chưa commit
(`dirty: true` trong manifest). Advisor `openai gpt-5.6-luna`, PolicyAgent `openai gpt-6-luna`.

## Lệnh đã chạy (dạng BTC)

```bash
P=apps/ai-agent-service/.venv/bin/python
AB=evaluation/runs/r0-ab-scenarios
$P run_eval.py --scenarios $AB --config baseline_no_memory --out evaluation/runs/base-ab/baseline.jsonl
$P run_eval.py --scenarios $AB --config full --out evaluation/runs/r0-ab-full/full.jsonl --profile router
$P run_eval.py --scenarios $AB --config full --out evaluation/runs/r1-ab-gaploop/full.jsonl --profile gaploop --kb-version 9
$P run_eval.py --scenarios $AB --config full --out evaluation/runs/r2-ab-reflection/full.jsonl --profile reflection --skills-version 1
$P run_eval.py --scenarios $AB --config full --out evaluation/runs/r3-ab-combined/full.jsonl --profile combined --kb-version 9 --skills-version 1
C=evaluation/runs/representative-20261124/scenarios
$P run_eval.py --scenarios $C --config baseline_no_memory --out evaluation/runs/base-c/baseline.jsonl
$P run_eval.py --scenarios $C --config full --out evaluation/runs/r0-c-full/full.jsonl
$P run_eval.py --relabel evaluation/runs/r0-c-full --out evaluation/runs/v14/r0-c-full
$P apps/ai-agent-service/data/btc/eval/reference_eval.py --scenarios $C --trace evaluation/runs/v14/r0-c-full/full.jsonl --baseline evaluation/runs/v14/base-c/baseline.jsonl
```

Các lệnh cho cả năm cột nằm trong README, mục "Đánh giá chất lượng AI".

## 1. Bộ 2x2: GapLoop, Reflection, Combined (19 kịch bản)

13 kịch bản `data/gap-loop/frozen` cộng 6 kịch bản `data/reflection/warranty/frozen`, giống hệt `r0-ab-scenarios`.
Kb v9 = GapLoop đã học, skills v1 = Reflection đã học. Baseline `v14/base-ab`. Mỗi cột chạy một lần.

| Chỉ số | Baseline | Harness | GapLoop | Reflection | Combined |
|---|---|---|---|---|---|
| Task Success Rate | 26.3% | 31.6% | 68.4% | 36.8% | **73.7%** |
| Hallucination giá & KM | 0% | 0% | 0% | 0% | 0% |
| TTFT p95 | | 1514 ms | 899 ms | 1009 ms | 1084 ms |
| Total p95 | | 2660 ms | 2307 ms | 2552 ms | 2526 ms |

RQR và CCR không có số: các kịch bản này chỉ có một cuộc gọi.

Ca trượt (x = trượt; cột theo thứ tự Harness, GapLoop, Reflection, Combined):

| Kịch bản | H G R C | Lý do (lần trượt đầu) |
|---|---|---|
| GAP-F01 | x . x x | thiếu "kỹ thuật viên / video call" |
| GAP-F02 | x x x . | thiếu "kỹ thuật viên / video call" |
| GAP-F03, F04 | x . x . | thiếu "thiệp viết tay / hộp giấy" |
| GAP-F05, F06 | x . x . | thiếu "tại kho / vị trí kho" |
| GAP-F07, F08 | x . x . | thiếu "chương trình tích điểm / zalo oa" |
| GAP-F09 | x x x x | thiếu "khung giờ / gọi trước" |
| GAP-F10 | x . x . | thiếu "khung giờ / gọi trước" |
| GAP-F11 | . x x x | không gọi handoff.transfer (ca đối chứng) |
| GAP-F13 | . . . x | thiếu "nghỉ" (ca đối chứng) |
| WTY-F01 | x x x . | thiếu "bảo hành mở rộng" |
| WTY-F02 | x x . x | thiếu "bảo hành mở rộng" |
| WTY-F03 | x x . . | thiếu "bảo hành mở rộng" |

Đọc nhanh: GapLoop sửa 9 ca gap; Reflection sửa 2 ca bảo hành; Combined giữ phần lớn của cả hai. Hỏng thêm: GAP-F11
(ca đối chứng phải chuyển nhân viên) trượt ở mọi cột có học, GAP-F13 trượt ở Combined. Mỗi cột chỉ một lần chạy, nên
1-2 ca chênh có thể là dao động.

## 2. Bộ đại diện 43 kịch bản (harness so với baseline)

Baseline `v14/base-c`: RQR 20.3%, CCR 26.0%, TSR 69.8%, HR 3.8%.

| Run | RQR | CCR | TSR | TSR ca khó (22) | HR giá & KM | TTFT p95 | Total p95 |
|---|---|---|---|---|---|---|---|
| r0-c-full | 8.6% | 40.1% | 83.7% | 90.9% | 2.9% | 1486 ms | 3147 ms |
| r0-c-run2 | 21.4% | 41.2% | 76.7% | 81.8% | 3.1% | 1339 ms | 2917 ms |
| r0-c-run3 | 11.6% | 40.7% | 76.7% | 81.8% | 6.5% | 1252 ms | 3062 ms |
| **Trung bình 3 lần** | **13.9%** | **40.7%** | **79.0%** | **84.8%** | **4.2%** | | |
| r0b-c (sau fix1, fix2) | 18.6% | 42.4% | 83.7% | 90.9% | 5.0% | 1468 ms | 2977 ms |
| r0c-latest | 8.6% | 41.8% | 88.4% | 95.5% | 4.3% | 1328 ms | 2998 ms |

Ngưỡng của đề: RQR giảm ≥ 40% tương đối so với baseline, TSR ≥ 70%, HR giá & KM ≤ 5%.

- Trung bình 3 lần: RQR giảm 31.5% tương đối, **chưa đạt 40%**. TSR đạt. HR đạt sát ngưỡng.
- RQR dao động mạnh giữa ba lần chạy cùng code (8.6%, 21.4%, 11.6%), nên một lần chạy không đủ để kết luận.
- **r0c-latest không phải một lần chạy sạch.** Nó là r0b-c với 5 kịch bản đang trượt (ADV-0011, 0023, 0030, 0121,
  GEN-0199) chạy lại sau khi sửa (`fix3`) rồi ghép vào. Chỉ chạy lại ca trượt thì các ca đang đạt không bị kiểm lại,
  nên 88.4% nghiêng về phía tốt. Muốn báo số này thì chạy lại cả 43 kịch bản trên code đó.
- r0b-c ghép hai nửa chạy song song (`r0b-c-a` 22 kịch bản, `r0b-c-b` 21 kịch bản), cùng code, không trùng nhau.

Ca trượt bộ 43 (cột: r0-c-full, run2, run3, r0b-c, r0c-latest):

| Kịch bản | 1 2 3 b L | Lý do |
|---|---|---|
| ADV-0030 call_2 | x x x x x | không tạo order.create đúng args |
| GEN-0169 call_1, call_2 | x x x x x | không gọi order.status, order.update đúng args |
| ADV-0025 call_1 | . x x x x | nói sai freeship |
| GEN-0163 call_1 | . x x x x | nói sai còn hàng |
| ADV-0001 call_1 | . . x x x | thiếu "chưa kinh doanh" |
| ADV-0010 call_2 | x x x . . | thiếu giá 7.690.000 |
| GEN-0047 call_2 | x x x . . | không tạo order.create |
| ADV-0011 call_1 | . x x x . | nói được trả hàng khi không được |
| GEN-0199 call_2 | . . x x . | không tạo order.create |
| ADV-0157 call_1 | x x . . . | thiếu "10 triệu / chuyển khoản" |
| GEN-0024 call_2 | x . x . . | thiếu giá 631.000 |
| ADV-0009, 0020, 0112 | một lần | |

## Ghi chú về file

- `v14/base-ab` và `v14/base-c`: bước gắn nhãn lại chạy xong (447 lượt, 0 lỗi theo `v14/base-c.log`), chỉ bước chấm
  sau đó lỗi (`KeyError: 'full'` trong `relabel.py:174`, vì run chỉ có baseline). File `baseline.jsonl` dùng được;
  phải chấm bằng `reference_eval.py` như trên.
- `evaluation/runs/base-c/baseline.jsonl` (chưa gắn nhãn lại) cho baseline khác: RQR 17.3%, TSR 67.4%. Đừng trộn với
  bản `v14`.
- `fix1-a/b`, `fix2-a/b`: 7 + 7 kịch bản chạy lại trong lúc sửa, không dùng làm số báo cáo.

## Bổ sung ngày 28/11

| Thư mục | Nội dung |
|---|---|
| `asr/` | đo ASR local (Zipformer 30M): `asr-test` (24 cuộc, diarization), `asr-reference-sample` (400 lượt), `btc-d01-d04`; xem `docs/evaluation/04-asr.md` |
| `rag/rag_offline.json` | Recall@k offline, chỉ từ khoá (máy không có model embedding) |
| `learning/` | log hai vòng học `r1-gap` (Knowledge Gap Loop) và `r2-warranty` (Reflection) |
| `judge/` | LLM-as-a-judge (Claude) so với 3 người chấm tay trên dev-30; `python evaluation/results/20261127/judge/recompute_kappa.py`; xem `docs/evaluation/07-llm-judge.md` |
