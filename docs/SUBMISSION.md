# Đối chiếu bài nộp

| Yêu cầu | Hiện thực / bằng chứng |
|---|---|
| Hệ thống chạy, GUI tự vận hành | README, `app/`, `static/`; chạy local hoặc Docker |
| Nội dung từ nút Đọc thử | `data/sources.json`, script thu thập, nội dung GUI; loại trang 1 |
| Không dùng bìa mục tiêu làm đầu vào | Hai target không nằm trong `data/references.json`; model chỉ nhận text nội dung |
| Ý tưởng rút từ nội dung | `project.json`: concept, rationale, evidence, xác minh đoạn và đúng trang |
| Nhận diện ổn định | `brand/brand.json`, font OFL; quy tắc phân cấp chữ và màu theo dòng sách |
| Sửa một chi tiết giữ phần còn lại | `01-speaking-before` → `02-speaking-after-detail`; hash lớp, PNG, video không cắt |
| Quản lý logo/font/màu tập trung | Trang Bộ nhận diện; upload logo/font và palette trên GUI |
| Đổi quy định rồi tự áp dụng | `03-speaking-after-brand`, `brand-uncut.webm`, snapshot nhận diện |
| Sách thứ hai | `04-writing-second-book`, `second-uncut.webm` |
| PNG đúng định dạng / cỡ | 1240 × 1754, bộ QA đọc metadata ảnh và bbox |
| Chỉnh bố cục trên GUI | Thanh trượt chữ/minh họa, bbox và cổng QA chặn chồng lấn |
| Kiểm soát chất lượng, số đo, kiểm tra sai | `docs/QUALITY.md`, `evidence/qa/report.json`, các PNG fault injection |
| Prompt, log, mã nguồn và Git | `prompts/`, `evidence/*/audit.json`, các commit; bản text nguồn không tái phân phối toàn bộ |
| Sơ đồ | `docs/ARCHITECTURE.md`, `docs/ARCHITECTURE.svg` |
| Thuyết minh ≤1 A4, đủ 6 câu | `docs/THUYET_MINH.pdf` |
| API key không nằm trong bài nộp | `.env` bị ignore; script đóng gói quét mẫu key và đối chiếu key thực |

Các video là tương tác GUI được Playwright điều khiển, quay liên tục từ trình duyệt. Không cắt, không ghép hay che lỗi. Có thời gian chờ API thật. Các ảnh gây lỗi QA là fixture tổng hợp, được tách và ghi nhãn; không dùng làm bìa nộp.

Đây là repo chạy được, không nộp một URL deployment. Mốc giữ link 7 ngày vì vậy không áp dụng; người chấm cần clone repo và dùng key của họ để gọi AI mới. Kết quả lưu sẵn chạy không cần key.
