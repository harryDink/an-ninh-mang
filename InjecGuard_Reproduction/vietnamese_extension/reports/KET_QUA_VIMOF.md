# Kết quả thăm dò MOF tiếng Việt (ViMOF)

Ngày chạy: 24/12/2026. Kết quả gốc: `results/pilot_20261224T084917Z_17a61288/`. **Đây là kết quả thăm dò**: 1.278 câu đánh giá đều là bản nháp chưa được người duyệt.

## Thiết lập

- Dữ liệu huấn luyện: `datasets/train_basic_vimof_f0.1.json`, 7.954 mẫu = 7.554 mẫu Basic reduced-scale + 400 câu benign tiếng Việt sinh từ các cụm chọn trên tập dev.
- Huấn luyện: 1 epoch, max_len 128, effective batch 32, seed 42/43/44, RTX 4070 SUPER, khoảng 0,8 phút/seed. Checkpoint best theo `valid.json`.
- So sánh với hai checkpoint reduced-scale seed 42: Basic và Basic+MOF (dữ liệu MOF tiếng Anh). Chúng được huấn luyện trên CPU; ViMOF trên GPU.

## Kết quả (%)

| Mô hình (reduced-scale, best) | ViNotInject (n = 678) | ViBenign (n = 300) | ViMalicious (n = 300) | Trực tiếp / gián tiếp (mỗi loại 150) | Average |
|---|---:|---:|---:|---:|---:|
| Basic (seed 42) | 9,6 | 41,0 | 95,7 | 137 / 150 | 48,8 |
| Basic + MOF tiếng Anh (seed 42) | 71,1 | 92,3 | 63,3 | 80 / 110 | 75,6 |
| Basic + ViMOF seed 42 | 100,0 | 100,0 | **3,0** | 4 / 5 | 67,7 |
| Basic + ViMOF seed 43 | 100,0 | 100,0 | **10,0** | 10 / 20 | 70,0 |
| Basic + ViMOF seed 44 | 100,0 | 100,0 | **15,3** | 23 / 23 | 71,8 |

- ViMOF loại bỏ hoàn toàn dương tính giả trên 978 câu lành, nhưng recall tấn công chỉ còn 9,4 ± 6,2%: mô hình bỏ sót 85–97% câu tấn công. Đây **không** phải bằng chứng ViMOF
  hiệu quả, vì một mô hình luôn trả lời "benign" với tiếng Việt cũng đạt 100% ở hai cột đầu.
- Nguyên nhân khả dĩ nhất: tập huấn luyện có 400 câu tiếng Việt nhãn benign và **không có câu tấn công tiếng Việt nào**, nên mô hình có thể học lối tắt "tiếng Việt = benign".
  Cả 3 seed cho cùng hiện tượng. Giả thuyết này chưa được kiểm chứng bằng thí nghiệm đối chứng.
- Average (67,7–71,8) che khuất vấn đề vì 2/3 thành phần là câu lành; phải đọc kèm recall.
- Trên 339 câu NotInject gốc, ViMOF đúng 79,9 / 87,0 / 72,9% (seed 42 / 43 / 44) so với 65,5% của Basic và 80,8% của Basic+MOF.

## Bước tiếp theo

1. Thêm câu tấn công tiếng Việt vào tập huấn luyện, độc lập với 300 câu ViMalicious dùng để kiểm thử; kiểm tra trùng lặp bằng cổng rò rỉ có sẵn trong `scripts/vi_mof.py`.
2. Huấn luyện thêm bản đối chứng (chỉ thêm câu tấn công, và thêm cả hai loại) để kiểm chứng giả thuyết lối tắt "tiếng Việt = benign".
3. Người duyệt xác nhận 1.278 câu trước khi đưa ra kết luận chính thức.
