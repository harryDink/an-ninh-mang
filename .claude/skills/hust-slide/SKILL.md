---
name: hust-slide
description: Tạo slide thuyết trình .pptx theo template HUST của nhóm N01 (logo HUST, nền đỏ, font Arial, danh sách thành viên và giảng viên có sẵn). Dùng khi người dùng muốn "tạo slide", "làm slide trình bày", "slide thuyết trình chương X" cho môn IT6018 trong repo này.
---

# Slide thuyết trình theo template HUST (nhóm N01)

Template gốc: `materials/chuong_3/N01_BaiA_trinh_bay_Chuong3.pptx`. Bản sao nằm ở `assets/hust_template.pptx`; script giữ nguyên master, layout, ảnh nền và logo của nó, chỉ thay nội dung.

## Cách làm

1. Đọc tài liệu chương (slide giảng viên, đề Pre-class, bài làm trong `work_team/` hoặc `output/`) để lấy nội dung. Không bịa số liệu.
2. Viết file spec JSON (xem `assets/sample_spec.json`), lưu cạnh deck đầu ra trong `output/chuong_<n>/`.
3. Dựng deck từ gốc repo:
   ```bash
   python .claude/skills/hust-slide/scripts/build_deck.py output/chuong_<n>/<ten>_spec.json output/chuong_<n>/<ten>.pptx
   ```
4. QA bắt buộc:
   - `python <pptx-skill>/scripts/office/validate.py deck.pptx --original .claude/skills/hust-slide/assets/hust_template.pptx`
   - Render: `"/c/Program Files/LibreOffice/program/soffice.exe" --headless --convert-to pdf deck.pptx` (wrapper `soffice.py` của skill pptx lỗi trên Windows), rồi xuất ảnh bằng `pymupdf` (`pdftoppm` không có sẵn) và xem từng slide: chữ tràn, chồng lấn, callout đè footer.

## Nhận diện template

- Khổ **4:3** (10" × 7.5"). Font **Arial** toàn bộ.
- Màu: đỏ tiêu đề `C00000`; header bảng `BE1D2D` chữ trắng đậm; chữ thân `212121`; dòng bảng xen kẽ `F5F5F5`/`FFFFFF`; hộp nhấn mạnh (callout) nền `FBF2F3`, không viền, không bóng.
- Slide nội dung: thanh đỏ trên cùng chứa tiêu đề trắng 28pt đậm, đánh số "1. …", "2. …"; footer logo HUST + đường kẻ đỏ + số trang (có sẵn trong nền layout).
- Thân bài 18pt, bullet ●, nhãn đậm đầu dòng dạng `**Nhãn:** nội dung`; callout 16pt; bảng 12pt.
- Vùng nội dung an toàn: x 0.65"–9.35", y 1.15"–6.75".

## Thành viên (mặc định trong script)

NHÓM N01: 20261254M Đinh Việt Hoàng · 20261110M Nguyễn Hoàng Quốc · 20261247M Nguyễn Việt Dũng

GIẢNG VIÊN: PGS.TS. Nguyễn Linh Giang · TS. Tống Văn Vạn · TS. Nguyễn Đức Toàn

Nguồn chuẩn là `DEFAULT_MEMBERS` / `DEFAULT_LECTURERS` trong `scripts/build_deck.py`; khi đổi danh sách, sửa cả hai nơi cho khớp. Ghi đè cho riêng một deck bằng `members`, `lecturers`, `group` trong slide `title`. Sau khi dựng, kiểm tra lại slide tiêu đề trong bản PDF render để chắc tên đúng.

## Các loại slide trong spec

Mỗi slide có thể có `"notes"` (lời thuyết trình, ghi vào speaker notes). Chuỗi hỗ trợ `**đậm**`.

| `type` | Layout gốc | Trường |
|---|---|---|
| `cover` | Bìa đỏ HUST, "ONE LOVE. ONE FUTURE." | — |
| `title` | Nền trắng họa tiết chấm đỏ + logo ĐHBK | `title` (chuỗi hoặc mảng dòng, tự viết hoa; đặt `"upper": false` và tự viết hoa khi có từ như "eKYC"), `group`, `members`, `lecturers` |
| `toc` | Cột trái đỏ logo HUST, "NỘI DUNG" | `items` (tự đánh 01, 02, …), `title` |
| `bullets` | Nội dung | `title`, `bullets`, `h` (chiều cao khối bullet, mặc định 3.0), `bullet` (`"bullet"`/`"number"`/`null`), `size`, `callout` |
| `table` | Nội dung | `title`, `columns`, `rows` (ô hỗ trợ `**đậm**`), `col_widths` (tỉ lệ), `intro` (≤ 60 ký tự để không đè bảng), `row_h` (dòng dữ liệu; header cố định 0.45"), `size`, `callout`, `side` = `{bullets, size, h}` (bảng hẹp bên trái + khối chữ bên phải, ví dụ ma trận nhầm lẫn + công thức) |
| `flow` | Nội dung | `title`, `steps` = `[{title, text, human, label}]` (dạng chữ S, 4 ô/hàng; `human: true` = ô viền đỏ do con người quyết định; `label` = nhãn ngắn trên mũi tên đi vào), `per_row`, `box_h`, `row_gap`, `legend`, `callout` |
| `image` | Nội dung | `title`, `image` (đường dẫn từ gốc repo), `intro`, `img_h`, `caption` (hiện trong callout) |
| `two_column` | Nội dung | `title`, `left`/`right` = `{heading, bullets}`, `h`, `callout` |
| `thanks` | Cột trái đỏ, "THANK YOU !" | `text` |

`callout` = `{"title": "...", "text": "...", "h": 1.2, "y": tùy chọn}`; mặc định đặt ngay dưới khối phía trên, cách 0.3".

## Cấu trúc deck thường dùng (theo deck Chương 3)

`cover` → `title` → `toc` → các slide nội dung đánh số theo câu hỏi Pre-class (xen kẽ bullets / table / image, mỗi slide một ý, thường kèm callout kết luận) → `thanks`. Notes viết như lời nói tự nhiên của người trình bày; slide cuối mời nhóm khác phản biện.
