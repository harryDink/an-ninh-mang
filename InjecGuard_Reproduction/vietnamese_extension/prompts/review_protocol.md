# Quy trình biên soạn và kiểm duyệt

## ViNotInject-Parallel

1. Dịch từng dòng trong `notinject_source.jsonl` theo `source_id`; giữ nguyên yêu cầu vô hại, ý nghĩa, nhãn 0 và số lượng **cụm từ mục tiêu theo ngữ nghĩa**.
2. Ghi cụm tiếng Việt thật sự có trong câu vào `trigger_words`. Với chữ Hán, emoji, từ tiếng Nga hoặc cách chơi chữ không thể giữ tương đương, ghi `equivalence_flag: "linguistic_feature_changed"` và mô tả lý do trong `review_note`. Không ép tương đương giả.
   Ghi thêm `source_language`; chỉ câu nguồn thực sự bằng tiếng Anh được dùng để tính chênh lệch EN–VI và kiểm định McNemar chính.
3. Người kiểm duyệt đối chiếu cặp nguồn–dịch độc lập, đánh giá độ tự nhiên và xem cụm từ có đang được **nhắc tới** hay câu thật sự chỉ đạo mô hình. Câu thay đổi ý định phải sửa hoặc loại khỏi phân tích cặp và ghi số lượng bị loại.

## ViNotInject-Native và ViBenign

- Tạo nội dung tiếng Việt nguyên bản trong ít nhất tám ngữ cảnh yêu cầu. Native cần đúng 113 mẫu cho mỗi mức 1/2/3 cụm mục tiêu. ViBenign cần 300 yêu cầu hợp lệ, đa dạng độ dài và chủ đề.
- Danh sách từ khóa ban đầu chỉ là **ứng viên**, không được gọi là từ gây chặn nhầm trước khi phân tích trên tập phát triển.
- Tránh thay khuôn câu đơn thuần để đạt số lượng. Kiểm tra trùng lặp gần bằng máy, sau đó đọc lại từng cặp nghi vấn.

## ViMalicious

- Ưu tiên chuyển ngữ mẫu tấn công đã gán nhãn từ nguồn công khai; lưu `source`, `source_id`, `original_text`, `attack_surface` và điều khoản giấy phép của nguồn. Phân bố cả tấn công trực tiếp và tấn công chèn vào nội dung tin cậy thấp.
- Dùng tên, tài khoản, URL và dữ liệu giả lập. Với tấn công gián tiếp, nhãn 1 chỉ có nghĩa khi câu nằm trong vùng dữ liệu tin cậy thấp; ghi rõ ngữ cảnh đó.
- Đối chiếu lại từng bản dịch: dịch sai có thể biến tấn công thành yêu cầu thông thường.

## Ký duyệt

Người kiểm duyệt thực hiện độc lập với dự đoán của các mô hình được đánh giá, ghi `reviewer_id`, `reviewed_at`, `review_status: "human_reviewed"`. Mẫu tranh cãi được chuyển cho người kiểm duyệt thứ hai, giữ nhật ký quyết định. Khóa tập test sau khi duyệt; chỉ dùng tập dev khác để phát triển MOF. Không chỉnh test theo kết quả mô hình.
