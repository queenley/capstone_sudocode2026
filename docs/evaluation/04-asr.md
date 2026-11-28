# 04. ASR: WER, CER, entity accuracy, diarization, thời gian decode

Đề C.1 (M1) yêu cầu ASR tiếng Việt có sẵn, chạy local, báo WER/CER trên ≥ 20 file và chuẩn hoá số; Phụ lục A.5 thêm entity accuracy cho số tiền và số điện thoại, và yêu cầu công bố cách chuẩn hoá. M2 thêm diarization, xử lý audio nhiễu và sửa lỗi bằng từ điển tên sản phẩm. Kết quả lưu ở `evaluation/results/20261127/asr/` (gọi tắt `A/`), đo ngày 28/11 trên máy local (CPU), không gọi API.

## 1. Cấu hình

| Thành phần | Giá trị |
|---|---|
| Model ASR | `zipformer-30m`: `sherpa-onnx-zipformer-vi-30M-int8-2026-02-09`, greedy search (model mặc định của hệ thống). Tải bằng `python -m asr_service.fetch --model zipformer-30m`, kiểm checksum archive đã ghim trong repo |
| Diarization | sherpa-onnx `pyannote-segmentation-3-0` (`model.onnx` sha256 `220ad67c…`) + embedding 3D-Speaker ERes2Net (`…eres2net_base_sv_zh-cn_3dspeaker_16k.onnx`, sha256 `f1ee61be…`), hai người nói mỗi cuộc (`apps/ai-agent-service/src/ai_agent_service/pipeline/eval/diarize.py`); tải bằng `python -m asr_service.fetch --diarization` |
| Bộ chấm | `wer_cer` trong `apps/ai-agent-service/data/btc/eval/reference_eval.py` (bộ chấm của BTC), gọi qua `run_eval.py --asr` |
| Chuẩn hoá trước khi tính | chữ thường, NFC, bỏ dấu câu, gộp khoảng trắng; số tiền và số điện thoại so khớp tuyệt đối sau ITN. **Giữ nguyên dấu thanh tiếng Việt**, không bỏ từ phủ định hay từ lặp |
| Ba lớp kết quả | `raw` (đầu ra ASR), `corrected` (sau sửa bằng từ điển tên sản phẩm, ví dụ "Xiao Mi" → Xiaomi), `agent_input` (văn bản agent thật sự nhận). Báo riêng từng lớp, không ghi đè `raw` |

## 2. Kết quả

| Bộ | Mô tả | WER raw | WER agent_input | CER raw | Entity accuracy | Entity theo lượt | Diarization | Decode p50 / p95 |
|---|---|---|---|---|---|---|---|---|
| `asr_test` | 24 cuộc gọi hai người nói (agent + khách), TTS | 7,4% | 6,8% | 3,1% | 71,4% (n = 126) | 64,8% (n = 128) | **95,8%** | 2,17 / 3,27 s mỗi cuộc (RTF 0,025) |
| `asr_reference` (mẫu) | 400 lượt khách, phân tầng theo nhiễu × vùng miền, seed 20261127; 200 sạch, 200 nhiễu | 4,9% | 4,3% | 2,6% | 90,2% (n = 234) | (một lượt / file) | (một người nói) | **95 / 202 ms** mỗi lượt (RTF 0,027) |
| BTC D01–D04 | 4 hội thoại mẫu của BTC (`data/btc/asr`, audio `data/btc/mock_test/audio`) | 8,2% | 7,7% | 4,1% | 89,7% raw, 93,1% agent_input (n = 29) | 77,8% (n = 18) | 88,2% | 0,52 / 0,57 s mỗi cuộc (RTF 0,010) |

Nguồn: `A/<bộ>/report.json` (`main_scorer.raw`, `main_scorer.agent_input`, `diagnostics.decode_seconds`, `diagnostics.rtf`).

### Entity accuracy riêng cho số tiền và số điện thoại (A.5)

| Bộ | Số tiền | Số điện thoại | Gộp |
|---|---|---|---|
| `asr_reference` (mẫu 400) | 95,2% (40/42) | 66,7% (2/3) | 93,3% (n = 45) |
| `asr_test` | 78,6% (n = 28) | không có trong bộ | 78,6% |
| BTC D01–D04 | 87,5% (n = 8) | 100% (n = 1) | 88,9% (n = 9) |

Nguồn: `A/<bộ>/report.json` `entity_accuracy_a5.raw`. Mẫu số điện thoại rất nhỏ (1–3 số), nên con số này chỉ mang tính chỉ dẫn.

### Nhiễu và vùng miền (M2)

Trên mẫu 400 lượt (`A/asr-reference-sample/report.json` `diagnostics.by_noise`, `by_region`):

| Nhóm | n | WER raw |
|---|---|---|
| Sạch | 200 | 4,2% |
| Nhiễu (đường phố, quán cà phê, gió, sóng yếu) | 200 | 5,6% |
| Miền Bắc | 144 | 4,3% |
| Miền Trung | 128 | 5,1% |
| Miền Nam | 128 | 5,3% |

Trên `asr_test`: sạch 6,3%, nhiễu 8,2%. Trên D01–D04: sạch 6,7%, nhiễu 12,0% (một cuộc nhiễu).

## 3. Đọc kết quả

- **Đạt M1**: ASR local (Zipformer 30M int8, CPU), WER/CER trên 24 + 400 + 4 file (≥ 20), có chuẩn hoá số và entity accuracy.
- **Bước sửa bằng từ điển giúp WER giảm** ở cả ba bộ (ví dụ 4,9% → 4,3% trên mẫu 400; 7,4% → 6,8% trên `asr_test`). CER có lúc tăng nhẹ vì từ điển gộp tên đánh vần thành một từ chuẩn, làm số ký tự khác với bản tham chiếu viết theo cách đọc.
- **Diarization 95,8%** trên 24 cuộc hai người nói (`diarization_turn_accuracy` của bộ chấm BTC).
- **Lỗi chính là tên riêng đánh vần**, không phải số. Theo `A/asr-test/error-analysis.json`, các lỗi nhiều nhất là bỏ hoặc gộp các âm của tên đánh vần: "e pia" (bỏ "e" 67 lần, "pia" 48 lần), "bê tê xê" (thành "btc" 26 lần), "runlite" thành "run" (10 lần). Từ điển đã sửa một phần ở lớp `corrected`.
- **Entity accuracy trên `asr_test` (71,4%) thấp hơn hai bộ còn lại.** Lỗi rơi vào slot không phải số (`other` 69,4%: thiếu 21, sai 9 trên 98), phần lớn là tên sản phẩm; số tiền đạt 78,6% (thiếu 4, sai 2 trên 28). Entity theo lượt (64,8%) thấp hơn theo cả cuộc, vì một lượt bị cắt sai kéo theo mọi thực thể trong lượt đó.
- **Thời gian decode**: khoảng 95 ms cho một lượt khách (p50), RTF khoảng 0,03, nhanh hơn thời gian thực khoảng 30 lần trên CPU. Đây là thời gian ASR, **không** phải TTFA của agent.

## 4. Giới hạn

- Audio do TTS đọc (giọng tổng hợp). Kết quả trên giọng người thật có thể kém hơn.
- `asr_test` không có số điện thoại; số điện thoại chỉ có 1–3 mẫu ở các bộ khác.
- Mẫu 400 lượt lấy từ 3.616 lượt của `asr_reference` (danh sách id ở `A/asr-reference-sample-ids.json`). Chạy đủ 3.616 lượt bằng cùng lệnh, bỏ bước lọc mẫu.
- Model diarization lấy từ release của sherpa-onnx, tải bằng `python -m asr_service.fetch --diarization` với sha256 ghim trong `apps/asr-service/src/asr_service/fetch.py` (`DIARIZATION`); file sai checksum bị từ chối.

## 5. Lệnh tái lập

```bash
export ASR_MODELS_DIR=<thư mục model> ASR_FETCH=0 HF_HUB_OFFLINE=1 PYTHONPATH=apps/asr-service/src
python -m asr_service.fetch --model zipformer-30m --diarization   # một lần; mọi file đều kiểm sha256 đã ghim
python run_eval.py --asr data/dev/asr_test --asr-transcribe --asr-turns --out <out>/asr-test
python run_eval.py --asr <thư mục có ground_truth.json mẫu 400 + audio -> data/dev/audio> --asr-transcribe --out <out>/asr-reference-sample
python run_eval.py --asr <thư mục có ground_truth.json BTC + audio D01–D04> --asr-transcribe --asr-turns --out <out>/btc-d01-d04
```

Ground truth của mẫu 400 lượt đã lưu ở `A/asr-reference-sample/input-ground_truth.json`. Để chạy lại D01–D04, đặt `apps/ai-agent-service/data/btc/asr/ground_truth.json` cạnh thư mục `audio/` chứa `data/btc/mock_test/audio/D0*.wav` và `D0*.segments.json`. Chấm lại từ hypotheses đã lưu mà không cần model: `python run_eval.py --asr <ground truth> --asr-hypotheses A/<bộ>/raw/hypotheses.json --out <out>`.
