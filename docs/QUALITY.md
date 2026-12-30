# Kiểm soát chất lượng và sai số đã quan sát

Điều kiện ưu tiên: **thông tin bắt buộc phải đúng dữ liệu đã nhập và đọc được**. Một bìa sai tháng hoặc tràn tiêu đề không thể phát hành, dù hình đẹp. Hệ thống tách chữ khỏi ảnh, đo bbox/tương phản, dùng OCR CPU độc lập đọc lại vùng chữ từ PNG và dùng AI kiểm tra riêng vùng minh họa.

## Cổng đang thực thi

- PNG dọc, cạnh ngắn >=1240; tỷ lệ gốc trong sai số làm tròn 0.002.
- Tất cả bbox chữ nằm trong lề 112 px, không chồng lấn nhau hay vùng minh họa.
- Tương phản chữ so với gradient thực bên dưới bbox >=4.5:1; font >=26 px.
- Tiêu đề, tên bộ, kỳ phát hành không rỗng. Nguồn có nội dung và đã loại trang 1.
- Mỗi ý tưởng có ít nhất hai trích đoạn ngắn, đối chiếu được với nội dung và đúng trang.
- RapidOCR ONNX Runtime chạy CPU đọc vùng chữ; tất cả tiêu đề/tên bộ/kỳ phát hành phải khớp sau chuẩn hóa khoảng trắng, case, dấu gạch và glyph trông giống nhau. Độ tin cậy thấp nhất >=0.85. Metadata Unicode gốc không bị đổi.
- Model thị giác chỉ nhận crop minh họa, trả pass=true, confidence >=0.8. Không có OCR, không có kết quả thị giác hoặc gặp lỗi API thì **không mở cổng xuất bản**.

Chỉnh sửa làm mất hiệu lực QA thị giác của phiên bản trước. Phải kiểm tra lại bản mới. Nhận diện mới không tự sửa các bìa đã lưu; người dùng áp dụng để tạo phiên bản khác có lịch sử.

## Phép đo fault injection

Chạy `python scripts/evaluate_qa.py`. Bảy ca có nhãn mục tiêu được định nghĩa trước khi chạy; đây là bộ ca nhỏ và tổng hợp, không có ý nghĩa ước lượng tỷ lệ lỗi ngoài thực tế.

| Ca | Nhãn theo mục tiêu dễ đọc/hoàn chỉnh | Kết quả hard QA |
|---|---|---|
| Bản hợp lệ | Chấp nhận | Chấp nhận |
| Màu chữ gần nền | Loại | Loại |
| Tiêu đề một từ quá dài | Loại | Loại |
| Thiếu kỳ phát hành | Loại | Loại |
| Hình đè vùng chữ | Loại | Loại |
| Chữ lệch 2 px khỏi lề brand, vẫn đọc rõ | Chấp nhận theo khả năng đọc | **Loại sai theo mục tiêu đọc được** |
| Minh họa hoàn toàn trong suốt | Loại | **Chấp nhận sai** |

Trong bộ bảy ca: phát hiện đúng 4 lỗi, bỏ sót 1 lỗi, chặn dư 1 ca, chấp nhận đúng 1 ca. Precision loại lỗi = 4/5 = 0.80, recall loại lỗi = 4/5 = 0.80. Xem số đo từng ngưỡng trong `evidence/qa/report.json` và PNG tương ứng. Nếu mục tiêu đổi thành “tuân thủ lề brand tuyệt đối”, ca lệch 2 px là loại đúng; phải nói rõ nhãn đang đánh giá.

Hai điểm sai cho thấy giới hạn: bbox không phản ánh nội dung pixel, còn quy tắc lề chặt hơn khái niệm dễ đọc. Cổng thị giác bổ sung để giảm bỏ sót, nhưng **chưa có tập gán nhãn đủ lớn để đo precision/recall của AI thị giác hoặc cả pipeline**. Không tuyên bố hệ thống đã đủ an toàn để tự phát hành hoàn toàn.

## Các lần sai thực tế trong lúc chạy

- Một ý tưởng Speaking lấy nội dung giới thiệu ZIM chung và cung cấp trích đoạn không khớp. Kiểm tra evidence chặn phát hành dù ảnh/typography đạt. Giữ phương án bị loại tại `evidence/drafts/rejected-generic-concept/`. Sau đó sửa planner: bỏ phần giới thiệu chung, dùng nội dung từ trang 4 và cho model chọn ID từ các đoạn trích có thật; không đủ hai dẫn chứng thì chặn trước khi gọi model ảnh.
- Với PNG Writing có chữ `Analysis` được dựng trực tiếp bằng font từ chuỗi đúng, model thị giác hai lần báo nhầm: lần đầu đoán ký tự Cyrillic giống Latin và khác dạng dấu gạch; lần sau bỏ sót chữ s cuối. Phản hồi gốc nằm tại `evidence/qa/real-failures/`. Đây là **false reject của bộ kiểm tra thị giác cũ**, không phải lỗi chính tả trong PNG.
- Cải tiến đã chạy thật: tách OCR CPU khỏi kiểm tra minh họa. OCR đọc đúng `ZIM ACADEMY`, `IELTS`, `Writing Task 2`, `Analysis`, `05-2026`; model chỉ kiểm tra vùng hình. Số đo OCR và phản hồi kiểm tra mới nằm trong project Writing, còn `qa-uncut.webm` ghi thao tác chạy lại. PNG trước/sau kiểm tra có cùng SHA-256.

Các lần gọi cũ vẫn giữ nguyên model/prompt/phản hồi, không đổi cờ fail thành pass trong log. Phiên bản QA mới có scope `illustration_crop` và kết quả OCR riêng. Không suy rộng các lần chạy này thành tỷ lệ lỗi của toàn hệ thống.

## Bằng chứng thực

Kết quả kỹ thuật và thị giác của từng bìa thật nằm trong `evidence/01...04/project.json`. Chỉ ghi pass nếu đã có phản hồi API thật; model, usage, thời gian và prompt đều lưu kèm. Mọi lần model chặn hoặc lỗi có trong audit. Kiểm chứng giữ nguyên lớp bằng SHA-256; test còn so sánh pixel nửa dưới trước/sau sửa kỳ phát hành.

Các ngưỡng là quy tắc nội bộ cho prototype. Còn thiếu kiểm tra glyph coverage đầy đủ, OCR đa ngôn ngữ đã được benchmark, proof in CMYK/bleed, đánh giá tính phù hợp văn hóa/pháp lý, bộ dataset ảnh lỗi có gán nhãn và độc lập người chấm. Ưu tiên tuần tiếp theo là xây bộ đó và hiệu chỉnh cổng thị giác theo dữ liệu, rồi mới cân nhắc bỏ duyệt tay.
