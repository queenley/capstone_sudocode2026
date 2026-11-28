# Bộ kịch bản của BTC

Đặt các file kịch bản của Ban tổ chức vào thư mục này, rồi chạy ở gốc repo:

```bash
python run_eval.py --scenarios data/btc-test
```

Trên máy chưa cài gì, một lệnh làm luôn phần cài đặt, bật Postgres và chép trace ra `evaluation/runs/<tên>/trace.jsonl`:

```bash
scripts/evaluation/full.sh --scenarios data/btc-test --only main
```

Lệnh `run_eval.py` chạy cả hai cấu hình (`full` và `baseline_no_memory`) trên cùng bộ kịch bản, rồi dùng `apps/ai-agent-service/data/btc/eval/reference_eval.py` in bảng chỉ số RQR, CCR, TSR, HR so với baseline. Trace và `report.json` được ghi vào `evaluation/runs/<mã run>/`.

Yêu cầu với file:

- Mỗi file `*.json` là một kịch bản theo `apps/ai-agent-service/data/btc/schemas/scenario_format.md`, đặt ngay trong thư mục này (không đọc thư mục con).
- File không phải `.json` (như file này) và file có tên bắt đầu bằng `_` được bỏ qua.
- Chỉ cần một file không đọc được hoặc sai định dạng là lệnh dừng, in `Rejected <tên file>: <lý do>` và không gọi model nào. Sửa hoặc bỏ file đó rồi chạy lại.

Trước khi chạy cần chuẩn bị môi trường Python, Postgres và `OPENAI_API_KEY` theo mục 6.1 của [README](../../README.md#61-chuẩn-bị-một-lần).
