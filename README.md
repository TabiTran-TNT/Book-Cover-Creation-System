# ZIM Cover Studio

Ứng dụng web tạo bìa sách từ **nội dung bản đọc thử**, dành cho biên tập viên xuất bản ZIM. AI tìm một ý tưởng có dẫn chứng trong sách và tạo minh họa; chữ, logo, nền và bố cục được dựng thành các lớp độc lập. Sửa một dòng chữ không gọi lại model ảnh.

![Giao diện](evidence/studio-final.png)

## Chạy trên máy khác

Yêu cầu: Python 3.11 hoặc 3.12, trình duyệt hiện đại, kết nối Internet khi tải bản đọc thử hoặc gọi OpenAI. Không cần GPU, Node.js hay tài khoản thiết kế.

```bash
git clone https://github.com/TabiTran-TNT/Book-Cover-Creation-System.git
cd Book-Cover-Creation-System
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -c constraints.txt
Copy-Item .env.example .env
notepad .env
```

macOS / Linux:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt -c constraints.txt
cp .env.example .env
# Mở .env bằng trình soạn thảo của bạn.
```

Chỉ cần **OPENAI_API_KEY** có billing và quyền dùng model ảnh. Điền trong `.env`, không điền trong mã nguồn:

```dotenv
OPENAI_API_KEY=your-key-here
OPENAI_TEXT_MODEL=gpt-4.1-mini
OPENAI_IMAGE_MODEL=gpt-image-2
OPENAI_IMAGE_QUALITY=medium
OPENAI_VISION_QA=1
```

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
```

Mở **http://127.0.0.1:8765**. File `.env` được đọc lại mỗi khi gọi AI; điền key sau khi mở app cũng được. Key không được đưa vào API trả về, log hay Git.

**Không có API key:** chọn sách rồi bấm **Mở kết quả AI đã lưu** để xem, chỉnh chữ/bố cục, cập nhật nhận diện và tải bản nháp từ kết quả có sẵn. Đây là phát lại kết quả đã lưu, không giả lập một lần sinh AI mới. Tạo mới và kiểm tra thị giác cần key.

Khi chưa có nội dung cục bộ, app tự tải bản đọc thử công khai từ URL cố định của ZIM rồi loại trang 1. Nếu nguồn không truy cập được, tải PDF bằng ô trên giao diện. Có thể chuẩn bị trước bằng `python scripts/collect_sources.py`. Bản text nội dung được giữ cục bộ, không phân phối lại toàn bộ trong Git.

## Quy trình trên GUI

1. Chọn sách hoặc tải PDF; kiểm tra tiêu đề, dòng sách, kỳ phát hành và nội dung đã trích xuất. Xác nhận không dùng bìa sách mục tiêu. PDF upload luôn bỏ trang đầu; nếu PDF có nhiều trang bìa, loại chúng trước khi tải.
2. Chọn 1–3 phương án, bấm **Tạo bìa bằng AI**. GUI thể hiện hàng đợi, phân tích nội dung, vẽ minh họa và kiểm tra. Job ID được giữ trong trình duyệt để theo dõi sau khi tải lại trang.
3. Chọn một chi tiết, đổi chữ rồi **Lưu thay đổi này**. Hệ thống tạo phiên bản mới và hiển thị các lớp được giữ nguyên dựa trên SHA-256. Thanh trượt hỗ trợ chỉnh vị trí khối chữ/minh họa trong giới hạn nhận diện.
4. Tab **Kiểm tra** hiển thị số đo và ngưỡng từng tiêu chí. Chạy kiểm tra thị giác sau mỗi lần sửa. Chỉ nút **Xuất PNG đã kiểm tra** được bật khi đủ cổng kiểm tra; bản chưa đạt vẫn tải được dưới nhãn bản nháp.
5. Trang **Bộ nhận diện** quản lý wordmark/logo, font và màu cho từng dòng sách. Bìa mới tự áp dụng cấu hình mới. Với bìa cũ, bấm **Áp dụng bộ nhận diện hiện tại** để tạo phiên bản mới. Bìa cũ và snapshot nhận diện của nó vẫn được giữ.
6. **Thư viện & lịch sử** mở các bìa đã lưu. Mỗi bìa có ZIP gồm PNG các phiên bản, minh họa gốc, prompt và audit log.

## Bằng chứng nộp bài

Xem [bảng đối chiếu yêu cầu](docs/SUBMISSION.md), [sơ đồ hệ thống](docs/ARCHITECTURE.md), [báo cáo QA](docs/QUALITY.md) và [thuyết minh một trang](docs/THUYET_MINH.pdf).

| Bằng chứng | Đường dẫn |
|---|---|
| Sách 1, trước chỉnh sửa | `evidence/01-speaking-before/cover.png` |
| Sách 1, sau sửa riêng kỳ phát hành | `evidence/02-speaking-after-detail/cover.png` |
| Sách 1, sau đổi quy định màu | `evidence/03-speaking-after-brand/cover.png` |
| Sách 2 từ bản đọc thử khác | `evidence/04-writing-second-book/cover.png` |
| Tạo và sửa chi tiết, video không cắt | `evidence/videos/first-uncut.webm` |
| Đổi quy định nhận diện trên GUI, video không cắt | `evidence/videos/brand-uncut.webm` |
| Tạo sách thứ hai, video không cắt | `evidence/videos/second-uncut.webm` |
| Kiểm tra lại bằng OCR + AI minh họa, video không cắt | `evidence/videos/qa-uncut.webm` |
| Số đo, ca lỗi QA và trường hợp kiểm tra sai | `evidence/qa/report.json` |
| Chi phí ước tính từ usage API | `evidence/costs.json` |
| Log và prompt nguyên văn không chứa key | `evidence/*/audit.json`, `prompts/` |

PNG dọc **1240 × 1754**, tỷ lệ xấp xỉ bìa tham chiếu 2481 × 3508 (sai số do làm tròn < 0.002). Đây là bìa trước dạng raster theo đề, chưa phải file in CMYK có gáy, bìa sau và bleed.

## Nguồn và giới hạn

- Hai sách mục tiêu: Speaking Tests Analysis 06/2026 và Writing Task 2 Analysis 05/2026. URL trang sách, URL PDF đọc thử, số trang, trang bị loại và hash nguồn nằm trong [data/sources.json](data/sources.json).
- Bìa tham chiếu là Writing Task 1 tháng 06/2026, Writing Task 1 tháng 05/2026, Writing Task 2 tháng 04/2026 và Speaking tháng 05/2026, **khác cả hai sách mục tiêu**. [Danh sách nguồn](data/references.json). Các ảnh này chỉ được xem để rút quy tắc bố cục/màu, không cắt ghép vào bìa và không đưa bìa mục tiêu vào model.
- Quy định brand là **suy luận từ mẫu**, không phải brand manual chính thức. Font Be Vietnam Pro được đóng gói theo OFL, không tuyên bố đây là font gốc của ZIM.
- Model ảnh chỉ nhận ý tưởng nội dung và quy định thiết kế đã rút ra. Nó không nhận bitmap bìa tham chiếu; không dùng ảnh bìa có sẵn làm nguyên liệu ghép.
- Bộ cổng kiểm tra là kiểm chứng nguyên mẫu, chưa chứng minh đủ an toàn để tự phát hành không có con người. AI thị giác có thể chấp nhận lỗi; báo cáo ghi rõ phạm vi và các lỗi đã biết.
- Chữ được đối chiếu bằng RapidOCR ONNX Runtime chạy CPU, độc lập với AI kiểm tra crop minh họa. OCR đã kiểm thử với các tiêu đề tiếng Anh trong hai mẫu; chưa benchmark mọi ngôn ngữ/font tùy biến.
- Chỉ phân tích tối đa 22.000 ký tự đầu của nội dung cho mỗi lần tạo ý tưởng; giao diện giữ toàn bộ text đã trích xuất để người dùng xem. Không có OCR cho PDF scan. Không có inpainting vật thể trong MVP; chức năng sửa chi tiết đã triển khai là chữ và bố cục.
- Prototype dùng chung thư viện cho một nhóm. Chạy mặc định trên loopback. Cấu hình VPS có xác thực reverse proxy được mô tả riêng, chưa triển khai cloud hay kiểm thử tải thực tế.

## Kiểm thử và tái lập

```bash
python -m pip install -r requirements-dev.txt -c constraints.txt
python -m unittest discover -s tests -v
python scripts/evaluate_qa.py
```

Các phép thử kiểm tra pixel ngoài vùng chữ, hash các lớp trước/sau chỉnh sửa, thay brand, OCR đọc từ pixel, tràn chữ, tương phản, thiếu metadata, lỗi PDF, xung đột revision, queue có giới hạn, restart, job idempotency và API. Các ca QA là **fault injection có chủ đích**, không phải benchmark thống kê trên ảnh thực.

Prompt hệ thống và prompt ảnh được giữ nguyên văn. Nội dung bản đọc thử là tài liệu của nhà xuất bản nên log phân phối trong Git thay phần body bằng hash và tham chiếu nguồn; bản log đầy đủ chỉ ở `runtime/` cục bộ. Có thể dựng lại payload và xác minh hash:

```bash
python scripts/collect_sources.py
python scripts/reconstruct_prompt.py evidence/04-writing-second-book/project.json
```

Kết quả dựng lại nằm trong `runtime/reconstructed-prompt.json` và không được commit. Các prompt ở phiên bản cũ có ghi `source_context_mode=legacy_first_22000`; script hỗ trợ cả hai cách trích nội dung.

Video được quay bằng Playwright trên Chrome, không cắt và không thêm khung hình giả:

```bash
python -m playwright install chromium ffmpeg
python scripts/record_evidence.py first
python scripts/record_evidence.py brand
python scripts/record_evidence.py second
python scripts/package_evidence.py
```

Các lệnh `record_evidence.py` gọi AI thật và có phí. Script tự chọn Chrome trên Windows nếu đã cài; trên Linux dùng Chromium do Playwright cài. Giữ máy chủ chạy ở terminal khác.

## Triển khai một VPS

Đề xuất ban đầu: **2 vCPU / 4 GB RAM / 20 GB SSD**, không GPU; 4 vCPU / 8 GB nếu xử lý PDF lớn thường xuyên. Đây là đề xuất cần đo tải, không phải số liệu benchmark. AI chạy ở OpenAI; VPS chạy GUI, API, SQLite, dựng PNG và worker hàng đợi.

```bash
docker compose up --build -d
```

App bind ra host tại `127.0.0.1:8765`. Chạy **một process Uvicorn / một worker tạo ảnh**. Queue SQLite giữ tối đa 8 job chưa xong; vượt giới hạn trả 429. Key idempotency ngăn gửi đúp từ thao tác thông thường. API không tự retry lệnh tạo ảnh có phí khi timeout, vì lệnh đó có thể đã được nhà cung cấp tính phí.

SQLite WAL và snapshot/PNG nằm trong volume; brand và assets cũng có volume. Khi restart: job còn `queued` được chạy tiếp, job đang `running` chuyển `failed` có thông báo, các phiên bản đã lưu vẫn còn. Không có cơ chế exactly-once xuyên nhà cung cấp API; cần người dùng kiểm tra trước khi tạo lại sau timeout. Sao lưu volume và SQLite bằng backup API, không chép mỗi file DB đang mở.

Nếu mở cho nhóm qua Internet, đặt Caddy HTTPS với `basic_auth` phía trước; xem [deploy/Caddyfile.example](deploy/Caddyfile.example). Không mở trực tiếp cổng ứng dụng ra Internet. Caddy yêu cầu password hash trong cấu hình; [tài liệu chính thức](https://caddyserver.com/docs/caddyfile/directives/basic_auth). Cấu hình Docker/Caddy chưa được chạy trong môi trường bài thi.

## Các lệnh API chính

Tài liệu OpenAPI tại `/docs`. Các API gồm `POST /api/jobs`, `GET /api/jobs/{id}`, `PATCH /api/projects/{id}`, `PUT /api/brand`, `POST /api/projects/{id}/qa`, và tải bundle/PNG. Job chạy tuần tự để kiểm soát chi phí. Chỉnh sửa dùng số phiên bản kỳ vọng; nếu người khác đã sửa trước, API trả 409 để tránh ghi đè.

API OpenAI được đối chiếu với [Image API](https://developers.openai.com/api/reference/resources/images/methods/generate) và [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create). Model được cấu hình qua `.env` để thay khi tài khoản hoặc vòng đời model thay đổi. Xem bảng giá tại [OpenAI Pricing](https://developers.openai.com/api/docs/pricing) trước khi sử dụng thực tế.
