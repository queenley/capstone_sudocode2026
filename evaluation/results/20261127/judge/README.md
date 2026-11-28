# LLM-as-a-judge và chấm tay (dev-30)

Đối chiếu LLM judge với người chấm theo yêu cầu C.4 (M2) của đề: rubric rõ ràng, nhóm tự chấm tay ≥ 20 mẫu, báo tỷ lệ đồng thuận.

- **Mẫu:** 30 kịch bản của `data/dev` (10 `SCN-ADV`, 20 `SCN-GEN`), chấm theo từng cuộc và gộp theo kịch bản × tiêu chí. Có **160 ô** (kịch bản × tiêu chí áp dụng) có đủ verdict của judge và của cả ba người.
- **Rubric:** `apps/ai-agent-service/data/btc/eval/llm_judge_rubric.json`. Mỗi tiêu chí J01–J12 có điều kiện áp dụng và điều kiện PASS cụ thể, không chấm điểm 1–10.
- **Judge:** model Claude, chạy trực tiếp trong Claude (không qua API của repo).
  - Chính: Claude Opus 5.5, effort low.
  - Đối chứng: Claude Haiku, effort low.
- **Người chấm:** ba thành viên (Ngân, Đại, Bách), chấm độc lập. Ground truth của người là đa số của ba người.

## File

| File | Nội dung |
|---|---|
| `xlsx/kappa-dev-30.xlsx` | sheet chấm của nhóm: verdict theo kịch bản, bảng 2×2 và kappa từng người, chi tiết theo cuộc |
| `xlsx/kappa-chi-tiet.xlsx` | verdict theo cuộc và theo kịch bản của 2 judge và 3 người, kèm trích dẫn; kappa theo tiêu chí |
| `xlsx/kappa-ket-qua.xlsx` | bảng kappa tổng hợp |
| `verdicts_by_call.csv`, `verdicts_by_scenario.csv`, `kappa_by_criterion.csv` | xuất nguyên văn từ `kappa-chi-tiet.xlsx` để đọc và tính lại không cần Excel |
| `recompute_kappa.py` | tính lại tỷ lệ đồng thuận và Cohen's kappa từ `verdicts_by_scenario.csv` (chỉ thư viện chuẩn) |
| `kappa_recomputed.json` | kết quả của script, kèm kappa theo tiêu chí và giữa từng cặp người chấm |
| `pipeline-check-SCN-GEN-0024.json` | chấm lại một kịch bản bằng rubric của repo để kiểm đường chạy |

## Tái lập

```bash
python evaluation/results/20261127/judge/recompute_kappa.py
```

Kết quả ngày 28/11 trùng khớp với `kappa-ket-qua.xlsx` ở cả 8 cặp judge–người (ví dụ Opus so với đa số người: kappa 0,896, đồng thuận 95,0% trên 160 ô).

## Giới hạn

- Transcript của 30 kịch bản được chấm là một lần chạy hệ thống riêng trên bộ dev-30. File trace của lần chạy đó **không** nằm trong repo; chỉ có verdict, trích dẫn và ghi chú.
- Chạy lại judge Claude trên một run bằng lệnh của repo (cần `ANTHROPIC_API_KEY`; judge mặc định `claude-opus-5-5`, `JUDGE_MODEL=claude-haiku-5-5` cho judge đối chứng):

  ```bash
  ANTHROPIC_API_KEY=... python run_eval.py --judge-run <run> --out <out>
  python run_eval.py --judge-sample <out> --sample-size 20
  python run_eval.py --judge-agreement <out>/human-review
  ```
