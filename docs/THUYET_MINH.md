# ZIM Cover Studio - Thuyết minh giải pháp

## 1. Người dùng và hình thức sản phẩm

Biên tập viên phụ trách sách định kỳ của ZIM dùng một web app: chọn bản đọc thử, xem nội dung, tạo phương án, sửa chi tiết, kiểm tra và tải PNG. Công việc chuyển từ viết brief rồi chờ designer sang kiểm tra nguồn và lựa chọn phương án. Web app không yêu cầu biết phần mềm đồ họa; plugin Figma bị loại vì chưa có bằng chứng cả đội dùng Figma. Key được người quản trị đặt một lần trên máy chủ, người biên tập thao tác trên GUI.

## 2. Quyết định thiết kế quan trọng nhất

Tách AI minh họa khỏi typography và nền. Model tạo một cảnh có ý tưởng; Pillow dựng chữ thật bằng font, theo các lớp bất biến. Sửa kỳ phát hành chỉ đổi lớp chữ; đổi palette chỉ đổi nền, được chứng minh bằng hash và pixel. Loại phương án sinh nguyên tấm bìa vì chữ khó bảo đảm đúng và mỗi lần sửa có thể làm trôi bố cục. Mỗi revision giữ snapshot nhận diện; thay đổi brand chỉ tác động khi tạo mới hoặc bấm áp dụng.

## 3. Quy luật nhận diện và bằng chứng cụ thể

Trên Writing Task 1 05/2026 và 06/2026, Writing Task 2 04/2026, Speaking 05/2026: màu phân biệt dòng kỹ năng, còn tháng là một trường chữ riêng; đổi chủ đề hình không làm đổi khung phân cấp wordmark → IELTS đậm → tên bộ → tháng. Khoảng thở phía trên dành cho chữ, cảnh isometric nằm dưới. Hệ thống mã hóa điều này trong một hồ sơ brand có palette, font, logo và lề. Đây là suy luận từ mẫu, không giả định đã có brand manual chính thức. Không dùng bìa hai sách mục tiêu.

## 4. Rủi ro hàng tháng và ưu tiên một tuần tiếp theo

Rủi ro lớn là lấy phần giới thiệu chung làm ý tưởng, sai kỳ phát hành và QA thị giác chặn sai/bỏ sót. Một phương án generic đã bị chặn do evidence không khớp; planner sau đó bỏ phần giới thiệu và chọn ID từ đoạn trích có thật. Hai lần AI đọc sai chữ đúng được giữ log; bản cuối tách OCR CPU khỏi QA minh họa. Bộ 7 ca tổng hợp có 1 false accept và 1 false reject của hard QA, không phải benchmark pipeline. Nếu có một tuần: tạo tập ảnh lỗi gán nhãn độc lập, đo/hiệu chỉnh cổng và OCR đa font trước khi tự phát hành không duyệt tay.

## 5. Chạy trên một VPS và xử lý sự cố

Đề xuất 2 vCPU, 4 GB RAM, 20 GB SSD, không GPU; cần đo tải để chốt. VPS chạy GUI/FastAPI, một worker, Pillow, OCR ONNX và SQLite WAL; OpenAI chạy suy luận/sinh ảnh bên ngoài. Queue lưu bền tối đa 8 job, chạy tuần tự; yêu cầu trùng có idempotency, sửa có kiểm tra revision. Restart tiếp tục job đang chờ, đánh dấu job đang chạy là failed để tránh gọi API tính phí hai lần; giữ PNG/log đã lưu. Docker có volume, restart policy; Caddy HTTPS + xác thực là cấu hình đề xuất, chưa deploy/benchmark cloud. Sao lưu SQLite bằng backup API.

## 6. Chi phí, sử dụng AI và phần chưa làm

Từ usage đã lưu và giả định giá Standard: khoảng $0.061/minh họa sinh ra; khoảng $0.091/bìa được chọn nếu phân bổ cả phương án bị loại và các lần kiểm tra lại. Đây là ước tính, không phải hóa đơn; chưa tính thuế/VPS/Codex, log legacy có thể thiếu một số lượt review. Codex hỗ trợ code, prompt, test và tài liệu; GPT-4.1 mini tìm ý tưởng/QA, GPT Image 2 tạo hình, RapidOCR đọc chữ cục bộ. Chưa làm inpainting vật thể, OCR scan/đa ngôn ngữ có benchmark, tài khoản theo người dùng và file in CMYK/gáy/bleed; không tính các mô tả đó là tính năng đã có.