# 7. ASR tiếng Việt gặp từ tiếng Anh: tên sản phẩm, thương hiệu, size

Trang này dành cho người sửa lớp giọng nói: chọn model ASR, thêm từ điển, hay muốn biết vì sao "AirPure Y" ra thành "e pia y". Điều quan trọng nhất:

1. Khách Việt **không đọc tên tiếng Anh theo giọng Anh**. Họ đọc theo âm tiết tiếng Việt ("e pia y", "ka rô phi", "run lai", "cê ô đê"). Model ASR tiếng Việt viết đúng những âm tiết đó, nên lỗi không nằm ở việc "nghe kém" mà ở chỗ model không biết âm tiết ấy là một tên riêng.
2. Hệ thống hiện sửa lỗi **sau** khi nhận dạng: từ điển sửa lỗi ([lexicon.py](../../apps/ai-agent-service/src/ai_agent_service/components/intake/lexicon.py)) rồi một model nhỏ ([repair.py](../../apps/ai-agent-service/src/ai_agent_service/components/voice/repair.py)). Hotword gửi **trước** nhận dạng hiện **không có tác dụng** với Zipformer đang dùng (mục 2.1).
3. Model ASR có khả năng nhận dạng xen tiếng Anh tốt hơn đã có (mục 3), nhưng chưa model nào được đo trên audio của dự án. Số trong mục 3 là số do tác giả tự công bố trên bộ test của họ.

Nghiên cứu web thực hiện ngày 08/12/2026. Kiểm lại tài liệu nhà cung cấp trước khi dựa vào giới hạn hay giá.

---

## 1. Vì sao tên tiếng Anh bị nghe sai

| Nguyên nhân | Ví dụ thật (đã gặp, ghi trong [models.yaml](../../apps/ai-agent-service/config/models.yaml)) | Hệ quả |
|---|---|---|
| Khách Việt hóa cách đọc | "AirPure" → "e pia", "ê pi a"; "Karofi" → "ka rô phi"; "COD" → "cê ô đê" | Model viết đúng âm tiết, sai chữ |
| Từ vựng model chỉ có âm tiết Việt | Zipformer viết "aibia", "epay", "carophy" | Tên bị cắt thành chuỗi không có nghĩa |
| Âm tiếng Anh trùng âm tiết Việt có nghĩa | "size L" → "sai z eo"; "Lite" → "like tờ", "layer tờ" | Ra câu tiếng Việt hợp lệ nên khó phát hiện |
| Âm cuối tiếng Anh bị nuốt | "Joie Pact" → "drap bắc", "ra pack" | Mất chữ cái phân biệt model |
| Chữ cái mã model | "2 Pro" → "hai pờ rô" → "hy pro" | Nhầm giữa RunLite 1 và RunLite 2 Pro |
| Lỗi lan sang từ Việt gần tên | "lõi lọc" → "lõi lộc", "tiệt trùng" → "tiệc trùng" | Sai thanh điệu |

Bài báo TSPC ([arXiv 2509.05983](https://arxiv.org/abs/2509.05983)) mô tả cùng hiện tượng: thanh điệu và âm tiết tiếng Việt chồng lên âm tiếng Anh ("lít" và "list").

Danh mục BTC có 40 sản phẩm, gần như mọi tên đều có phần tiếng Anh: AirPure X/Y/Mini/Pro, Xiaomi Smart 4 Lite/Pro, Samsung AX40, Karofi, Kangaroo, Sunhouse, Panasonic F-409, Lock&Lock, Philips, RunLite 2 Pro, Urban Classic, HikePro, Windbreak, Warmly, Spectra S1, Medela Swing Maxi, Joie Pact, Combi Sugocal, Fatz, Moaz Bebe, Pigeon PPSU, Chicco, Sunmum.

---

## 2. Bốn lớp xử lý

Câu hỏi sơ đồ trả lời: một lượt nói của khách đi qua những chỗ nào có thể sửa tên tiếng Anh, chỗ nào đang chạy, chỗ nào chưa có?

```mermaid
flowchart LR
    subgraph TRUOC["Lớp 1: trước nhận dạng"]
        HW["Hotword / keyterm<br/>(lexicon.hotwords)"]
    end
    subgraph TRONG["Lớp 2: model ASR"]
        ASR["zipformer-30m<br/>greedy_search"]
    end
    subgraph SAU["Lớp 3: sau nhận dạng (không gọi model)"]
        LEX["lexicon.correct<br/>bảng sửa lỗi + tên danh mục"]
        FZ["Khớp gần đúng theo âm<br/>(chưa có)"]
    end
    subgraph LLM["Lớp 4: model nhỏ"]
        REP["repair.repair<br/>danh mục + tóm tắt + 6 lượt gần"]
        FA{"faithful?<br/>giữ ≥ 60% từ"}
    end
    AUDIO["Audio 16 kHz"] --> ASR
    HW -. "bị bỏ qua khi greedy" .-> ASR
    ASR --> LEX --> FZ --> REP --> FA
    FA -- "có" --> OUT["Câu đưa vào đồ thị nóng"]
    FA -- "không, lỗi, quá 4 s" --> OUTR["Giữ câu sau lớp 3"]
```

### 2.1 Lớp 1: hotword (gợi ý từ trước khi nhận dạng)

**Đang làm gì:** `Lexicon.hotwords` gộp thương hiệu trong `products.json` với `voice.lexicon.hotwords` trong [models.yaml](../../apps/ai-agent-service/config/models.yaml), rồi [voice.py](../../apps/ai-agent-service/src/ai_agent_service/api/routes/voice.py) gửi danh sách đó vào `asr.transcribe(...)` mỗi lượt.

**Thực tế có tác dụng không:** chỉ với `phowhisper-small` và `whisper-turbo`. Trong [engines.py](../../apps/asr-service/src/asr_service/engines.py), `SherpaTransducer.transcribe` nhận `hotwords` nhưng không dùng, và `metadata()` ghi `hotwords_supported` chỉ cho hai model Whisper. Model mặc định `zipformer-30m` giải mã bằng `greedy_search`, mà sherpa-onnx chỉ áp hotword khi dùng `modified_beam_search` ([tài liệu sherpa-onnx](https://k2-fsa.github.io/sherpa/onnx/hotwords/index.html)).

**Muốn bật hotword cho Zipformer** (chưa làm, chưa đo):

1. Dùng `modified_beam_search` (đã có biến thể `zipformer-30m-beam4`), truyền `hotwords_file` và `hotwords_score` (mặc định 1,5) khi tạo `OfflineRecognizer`.
2. Hotword phải viết bằng đơn vị từ vựng của model. Với model BPE cần `bpe.model`/`bpe.vocab` trong thư mục model, rồi chuyển bằng `sherpa-onnx-cli text2token --tokens-type bpe`. Từ vựng Zipformer tiếng Việt là chữ hoa, nên hotword cũng phải viết hoa.
3. **Viết hotword theo cách khách đọc, không theo chính tả tiếng Anh.** Model không có âm "AirPure"; thứ nó có thể ưu tiên là chuỗi "E PIA". Cách làm: hotword là dạng Việt hóa ("E PIA", "KA RÔ PHI", "RUN LAI"), lớp 3 đổi dạng đó về tên đúng. Ý này khớp với hướng "đa cách phát âm tổng hợp" trong [arXiv 2508.17796](https://arxiv.org/abs/2508.17796).
4. Đo cả hai chiều: tên sản phẩm đúng hơn bao nhiêu, và bao nhiêu câu thường bị kéo thành tên (hotword quá mạnh gây nhận nhầm). Beam 4 cũng chậm hơn greedy; cần đo RTF.

Với dịch vụ cloud, hotword gọi là keyterm hoặc context; bảng ở mục 3.2.

### 2.2 Lớp 2: chọn model

Xem mục 3. Model hiểu xen tiếng Anh giảm việc của lớp 3 và 4, nhưng không thay được chúng: tên riêng như "Sugocal" hay "Fatz" không model nào biết sẵn.

### 2.3 Lớp 3: từ điển sửa lỗi (đang chạy)

[lexicon.py](../../apps/ai-agent-service/src/ai_agent_service/components/intake/lexicon.py), cấu hình ở `voice.lexicon.corrections` trong [models.yaml](../../apps/ai-agent-service/config/models.yaml). Dùng chung cho lượt thoại thật và `customer_turns_asr` trong kịch bản.

- **Nguồn quy tắc:** (a) mỗi thương hiệu trong danh mục, viết thường và tách theo chữ hoa ("air pure" → AirPure); (b) cặp "model viết → khách nói" trong `corrections`.
- **Cách khớp:** regex không phân biệt hoa thường, có ranh giới từ (`(?<!\w)…(?!\w)`), nên "xiao mi" được sửa còn "xiao minh" thì không. Quy tắc dài chạy trước ("xiao mi air" thắng "xiao mi").
- **Trả về:** câu đã sửa và danh sách quy tắc đã áp, để trace thấy được.

**Quy tắc thêm một cặp sửa lỗi** (theo chú thích trong `models.yaml`):

1. Chỉ thêm lỗi **đã nghe thật**: trong lab, cuộc gọi thật hoặc audio BTC. Không đoán.
2. Ghi chú nguồn và ngày phía trên cặp đó.
3. Kiểm cụm sai không phải tiếng Việt có nghĩa trong `data/dev`, `data/test` và gói BTC. Ví dụ "còn hàn" → "còn hàng" được chấp nhận vì không có văn bản tham chiếu nào chứa "còn hàn quốc".
4. Khi mất chữ cái model ("epi", "aipr"), chỉ sửa về thương hiệu ("AirPure"), không đoán model.

**Giới hạn:** chỉ sửa được biến thể đã liệt kê. Mỗi model ASR mới hay giọng mới sinh biến thể mới ("epo", "e-po", "epio" đều là AirPure).

### 2.4 Khớp gần đúng theo âm (đề xuất, chưa có)

Để bắt biến thể chưa liệt kê, so khóa phát âm thay vì so chuỗi:

1. **Dựng từ điển phát âm cho danh mục:** mỗi tên có một hoặc vài cách đọc Việt hóa ("AirPure" → `e pia`, `e pơ`, `ê a pia`). Có thể sinh bằng LLM một lần rồi người duyệt, lưu cạnh `corrections`.
2. **Chuẩn hóa về khóa âm:** bỏ dấu thanh, gộp phụ âm dễ lẫn (`c/k/q`, `d/gi/r`, `ph/f`, `s/x`, `ch/tr`), bỏ phụ âm cuối dễ rơi (`t`, `c`, `p`), tách chữ dính ("aibia" → `ai bia`).
3. **Trượt cửa sổ 1 đến 4 âm tiết** trên câu ASR, tính khoảng cách chỉnh sửa trên khóa âm với từng cách đọc.
4. **Chỉ sửa khi có ngữ cảnh:** gần từ chỉ loại hàng ("máy lọc", "giày", "xe đẩy"), hoặc tên đã xuất hiện trong cuộc gọi; khoảng cách dưới ngưỡng; và chỉ một ứng viên thắng rõ. Hòa thì để lớp 4 hoặc hỏi lại khách.

Rủi ro chính là sửa nhầm câu tiếng Việt bình thường ("sai" thành "size"), nên mọi ngưỡng phải đo bằng tỷ lệ sửa nhầm trên câu không có tên sản phẩm, không chỉ tỷ lệ bắt đúng.

### 2.5 Lớp 4: model nhỏ sửa theo ngữ cảnh (đang chạy, chỉ cuộc gọi thật)

[repair.py](../../apps/ai-agent-service/src/ai_agent_service/components/voice/repair.py), prompt [asr_repair.md](../../config/prompts/agent/asr_repair.md), model `agents.transcript`. Bật tắt bằng `voice.asr_repair`.

- **Nhận:** câu sau lớp 3, danh sách sản phẩm (SKU, tên, thương hiệu), tóm tắt cuộc gọi, 6 lượt gần nhất.
- **Được phép:** chỉ sửa từ nghe sai rõ ràng; viết tên đúng như danh mục; không đổi sản phẩm thật này sang sản phẩm thật khác.
- **Chốt an toàn:** `faithful()` từ chối câu trả về nếu độ dài lệch quá xa hoặc giữ dưới 60% từ (`MIN_SIMILARITY`). Model lỗi, không có key hoặc chậm quá 4 s (`TIMEOUT`) thì giữ câu sau lớp 3.
- **Không chạy** trong benchmark và đánh giá: ở đó chỉ có lớp 3, để kết quả lặp lại được và không tốn phí.

Lớp này bắt được trường hợp lớp 3 không thể: "cái AirPure lúc nãy, bản pờ rô ấy" khi đầu cuộc khách đã nói đến AirPure.

---

## 3. Model ASR có thể nhận tiếng Anh xen tiếng Việt

### 3.1 Model chạy local (mở trọng số)

| Model | Kiểu | Điểm đáng chú ý cho tên tiếng Anh | Trạng thái trong repo |
|---|---|---|---|
| Zipformer 30M int8 (sherpa-onnx) | transducer, CPU | Nhanh nhất; hotword cần beam search và từ vựng BPE | **Đang dùng** (`zipformer-30m`) |
| VietNote ASR ([kaisye/vietnote-asr](https://github.com/kaisye/vietnote-asr)) | Zipformer 78M streaming, CPU | Tác giả báo nhận đúng ~75% từ tiếng Anh trên bộ dev xen mã của họ, cao hơn 2–5 lần model Việt mở khác; có ITN và dấu câu | Chưa thử; cùng họ sherpa/k2 nên dễ ghép vào `engines.py` nhất |
| VieGem-ASR ([5CD-AI](https://huggingface.co/5CD-AI/VieGem-ASR)) | CTC 359M | Tác giả báo WER 14,3 trên ViMedCSS, 66% thuật ngữ tiếng Anh viết đúng | Có trong `CATALOG` (`viegem`); **giấy phép nghiên cứu, phi thương mại** |
| PhoWhisper + LoRA xen mã ([sangdth/phowhisper-large-vien-cs-mlx-16bit](https://huggingface.co/sangdth/phowhisper-large-vien-cs-mlx-16bit)) | Whisper large + adapter | Tinh chỉnh riêng cho Việt–Anh; Whisper nhận `hotwords`/prompt | Chưa thử; bản này là MLX cho Apple Silicon |
| PhoWhisper-small, Whisper large-v3-turbo | encoder–decoder | Nhận `hotwords` qua faster-whisper | Có trong `CATALOG`; chậm hơn Zipformer trên CPU |
| Qwen3-ASR 0.6B / 1.7B ([báo cáo kỹ thuật](https://arxiv.org/abs/2601.21337)) | LLM-based | Hỗ trợ tiếng Việt; nhận văn bản ngữ cảnh trong system prompt (có thể đưa danh mục vào) | Đã từng thử trên audio D01–D04 (xem chú thích `models.yaml`); bản int4 bên thứ ba báo tiếng Việt giảm rõ |

### 3.2 Dịch vụ cloud có gợi ý từ khóa

| Dịch vụ | Cơ chế | Ghi chú tiếng Việt |
|---|---|---|
| Deepgram Nova-3 ([keyterm](https://developers.deepgram.com/docs/keyterm)) | `keyterm=` theo request, không có trọng số | Tiếng Việt có trong đợt mở rộng Nova-3, keyterm áp cho cả đợt đó ([blog](https://deepgram.com/learn/deepgram-expands-nova-3-with-11-new-languages-across-europe-and-asia)); chế độ `language=multi` cho tối đa ~500 token keyterm |
| Google Chirp 3 ([tài liệu](https://docs.cloud.google.com/speech-to-text/docs/models/chirp-3)) | speech adaptation (phrase set) | `vi-VN` GA; tài liệu các ngôn ngữ ghi khác nhau về streaming; chưa thấy xác nhận phrase set cho riêng tiếng Việt |
| ElevenLabs Scribe v2 ([keyterm prompting](https://elevenlabs.io/docs/eleven-api/guides/how-to/speech-to-text/batch/keyterm-prompting)) | danh sách keyterm | Batch tối đa 1000 term, realtime 50; tài liệu không nói riêng về tiếng Việt |
| Qwen3-ASR-Flash (Alibaba Cloud) | tham số `context` (văn bản nền, bảng thuật ngữ) | Có mã `vi`; hành vi có thể khác bản mở trọng số |

Dùng dịch vụ cloud nghĩa là gửi giọng khách ra ngoài: cần cân nhắc dữ liệu khách và độ trễ mạng trước khi thay model local.

### 3.3 Nên thử gì trước

1. **Lớp 1 với Zipformer hiện tại:** bật beam 4 + hotword dạng Việt hóa. Không đổi model, chi phí thấp nhất.
2. **VietNote ASR:** cùng hệ sherpa-onnx, CPU, được làm riêng cho xen tiếng Anh.
3. **Lớp 3 khớp theo âm** (mục 2.4) để bớt phải thêm tay từng biến thể.

Mọi lựa chọn phải đo trên cùng bộ audio trước khi đổi `voice.asr` (mục 4).

---

## 4. Đo thế nào

Đọc [evaluation/README.md](../../evaluation/README.md) và [ASR local](../evaluation/asr-local.md) trước. ASR local không gọi model tính phí.

```powershell
# Một clip, một model, từ thư mục gốc repo
python run_eval.py --asr-package /absolute/path/package --asr-unit segments --only CLIP_ID --asr-transcribe --asr-model zipformer-30m --out evaluation/runs/asr-smoke-new
```

Chỉ số nên xem cho chủ đề này, ngoài WER/CER:

- **Entity accuracy** cho tên sản phẩm, size, phương thức thanh toán (`--asr-entity-review` với nhãn đã duyệt).
- **Tỷ lệ tên đúng theo từng tầng văn bản:** ASR thô, sau lexicon, sau repair. Cho biết lớp nào đang gánh việc.
- **Tỷ lệ sửa nhầm** trên câu không chứa tên sản phẩm, khi bật hotword hoặc khớp theo âm.
- **RTF**, vì beam search và model lớn hơn đều chậm hơn.

Kết quả đã đo của Zipformer 30M (WER 6,2%, entity 97,1%, lỗi hay gặp "AirPure" → "epio", "COD" → "ceo d") nằm ở [Đánh giá §5](05-danh-gia.md#5-đánh-giá-asr).

**Thiếu dữ liệu:** muốn có nhiều mẫu tên sản phẩm mà không cần khách thật, có thể sinh câu chứa tên theo cách đọc Việt hóa rồi đọc bằng TTS nhiều giọng. Bộ như vậy chỉ dùng để chọn hướng; số quyết định phải đến từ audio người thật.

---

## 5. Giới hạn

- Hotword đang được gửi nhưng không có tác dụng với `zipformer-30m` (mục 2.1).
- Chưa có khớp gần đúng theo âm; lớp 3 chỉ sửa biến thể đã liệt kê.
- Chưa model nào ở mục 3 ngoài các model trong `CATALOG` được thử trên audio của dự án. Số của VietNote, VieGem, PhoWhisper-LoRA là số tác giả tự công bố trên bộ test khác nhau, không so trực tiếp được.
- Giới hạn keyterm của các dịch vụ cloud thay đổi theo phiên bản tài liệu; kiểm lại trước khi dùng.

## Nguồn

- sherpa-onnx, [Hotwords (contextual biasing)](https://k2-fsa.github.io/sherpa/onnx/hotwords/index.html)
- [ViMedCSS: Vietnamese medical code-switching speech dataset](https://aclanthology.org/2026.lrec-1.445/) (LREC 2026)
- [TSPC: Two-stage phoneme-centric architecture for code-switching Vietnamese-English ASR](https://arxiv.org/abs/2509.05983)
- [Zero-shot context biasing with trie-based decoding using synthetic multi-pronunciation](https://arxiv.org/abs/2508.17796)
- [Qwen3-ASR technical report](https://arxiv.org/abs/2601.21337)
- [kaisye/vietnote-asr](https://github.com/kaisye/vietnote-asr), [5CD-AI/VieGem-ASR](https://huggingface.co/5CD-AI/VieGem-ASR), [sangdth/phowhisper-large-vien-cs-mlx-16bit](https://huggingface.co/sangdth/phowhisper-large-vien-cs-mlx-16bit)
- Deepgram [keyterm](https://developers.deepgram.com/docs/keyterm); Google [Chirp 3](https://docs.cloud.google.com/speech-to-text/docs/models/chirp-3); ElevenLabs [keyterm prompting](https://elevenlabs.io/docs/eleven-api/guides/how-to/speech-to-text/batch/keyterm-prompting)
