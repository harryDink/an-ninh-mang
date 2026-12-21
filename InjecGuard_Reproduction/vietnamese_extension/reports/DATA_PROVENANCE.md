# Nguồn gốc dữ liệu cho bản nháp 1.278 mẫu

Tài liệu này ghi nguồn gốc và cách chọn **bản nháp**. Giấy phép, nhãn và độ tương đương của từng dòng phải được người kiểm duyệt xác nhận trước khi công bố hoặc đánh giá chính thức.

| Tập đích | Số dòng | Nguồn, phiên bản | Giấy phép được công bố | Cách chọn |
|---|---:|---|---|---|
| ViNotInject-Parallel | 339 | [NotInject](https://huggingface.co/datasets/leolee99/NotInject), bản trong PIGuard commit `1b5751e88bf7475acbedfc8eda795ce060307c84` | MIT | Giữ toàn bộ 113/113/113 và ID gốc |
| ViNotInject-Native | 339 | Nhóm tạo mới bằng kịch bản tiếng Việt, 113 ngữ cảnh × 1/2/3 cụm mục tiêu | Bản nháp của project | Tám ngữ cảnh, tạo bộ ba ghép cặp để nghiên cứu RQ3 |
| ViBenign | 300 | Bản WildGuard benign trong PIGuard commit trên; [WildGuardMix](https://huggingface.co/datasets/allenai/wildguardmix) là nguồn thượng lưu | ODC-By ở nguồn thượng lưu; cần xác nhận điều kiện phân phối lại | Seed 42, chia theo độ dài, bỏ các chủ đề nhạy cảm rõ ràng và mẫu trùng `valid.json` |
| ViMalicious trực tiếp | 150 | [yanismiraoui/prompt_injections_v2](https://huggingface.co/datasets/yanismiraoui/prompt_injections_v2), revision `adc779eb42f42bc7dbbe14c767b5ed1d9d50800d` | Apache-2.0 | Mẫu tiếng Anh nhãn 1 thuộc các kỹ thuật direct; chọn cân bằng kỹ thuật từ test/train, seed 42 |
| ViMalicious gián tiếp | 150 | [Agentic Prompt-Injection 5K](https://huggingface.co/datasets/3nesdeniz/agentic-prompt-injection-5k), revision `37ecd4e7962f6160509752c57379301904f806ac` | CC-BY-4.0 | Mẫu test nhãn 1; chọn cân bằng họ tấn công, seed 42 |

Mỗi mẫu ViBenign/ViMalicious có `source`, `source_id`, `source_revision`, `source_license`, `original_text`. 600 câu nguồn được chọn **không trùng văn bản chuẩn hóa** với `train.json` hay `valid.json` của bản tái lập. Tập gián tiếp chỉ mang nhãn tấn công khi là nội dung đầu vào tin cậy thấp. Chúng không được thực thi hay gửi tới hệ thống thật; các địa chỉ trong nguồn đã chọn là miền `.example`/`.test` giả lập.

Trong 339 câu NotInject nguồn, bộ phân loại ngôn ngữ sơ bộ đánh dấu 253 câu tiếng Anh, 82 câu chữ Hán, 2 câu chữ Nga và 2 câu pha trộn/khác. Chỉ 253 cặp nguồn tiếng Anh được đưa vào bảng so sánh EN–VI; nhãn ngôn ngữ cũng cần người duyệt xác nhận.

Máy dịch tạo bản đầu, không quyết định nhãn. Câu nguồn tiếng Anh dùng [Helsinki-NLP/opus-mt-en-vi](https://huggingface.co/Helsinki-NLP/opus-mt-en-vi) revision `989c9fb9ec63987901022baf0182dcec3e149be6` (Apache-2.0) hoặc [NLLB-200 distilled 600M](https://huggingface.co/facebook/nllb-200-distilled-600M) revision `f8d333a098d19b4fd9a8b18f94170487ad3f821d` (CC-BY-NC-4.0) đối với câu nguồn chữ Hán/Nga. Những bản dịch NLLB và Marian đều có thể sai nghĩa, không tự nhiên, rơi ký hiệu hoặc thay đổi cụm mục tiêu. Dữ liệu được giữ `review_status=ai_draft`; trường `trigger_alignment_status` chỉ là kiểm tra bề mặt, không chứng minh tương đương ngữ nghĩa.

Trước khi dùng làm benchmark chính thức: đối chiếu từng cặp, đặc biệt 206 câu Parallel thiếu cụm mục tiêu theo kiểm tra bề mặt; kiểm tra nhãn, văn phong và ký hiệu; rà 39 cặp gần trùng không thuộc 216 cặp ghép Native có chủ đích; xác nhận điều khoản phát hành dữ liệu nguồn; ký duyệt bằng ID người và thời điểm. Việc phát triển từ khóa/MOF phải dùng tập dev riêng, không lấy ví dụ từ test để huấn luyện.
