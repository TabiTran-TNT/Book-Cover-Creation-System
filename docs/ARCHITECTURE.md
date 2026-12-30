# Sơ đồ hệ thống và luồng dữ liệu

```mermaid
flowchart LR
  subgraph browser[Trình duyệt của biên tập viên]
    GUI[GUI: nội dung / phương án / sửa / QA]
  end
  subgraph vps[Một VPS: CPU, không GPU]
    API[FastAPI: upload PDF, job, revision]
    PDF[pypdf: bỏ trang 1, lấy text]
    DB[(SQLite WAL: queue, projects, events)]
    WORK[1 worker: điều phối từng bước]
    BRAND[brand.json + font + logo]
    RENDER[Pillow: nền / ảnh / chữ riêng]
    QA[QA: hình học, tương phản, evidence, OCR CPU]
    DISK[(PNG + illustration + snapshot + log)]
  end
  subgraph external[Dịch vụ bên ngoài]
    ZIM[ZIM: PDF đọc thử công khai]
    LLM[OpenAI text: ý tưởng và dẫn chứng]
    IMG[OpenAI image: chỉ minh họa]
    VISION[OpenAI vision: kiểm tra riêng minh họa]
  end
  GUI -->|JSON / PDF| API
  ZIM -->|PDF theo URL cố định| PDF
  API --> PDF
  PDF -->|Text nội dung, không có trang bìa| API
  API -->|Lưu job trước khi phản hồi| DB
  WORK -->|Nhận job đang chờ| DB
  WORK -->|Text tối đa 22.000 ký tự + prompt| LLM
  LLM -->|Ý tưởng JSON + dẫn chứng| WORK
  WORK -->|Ý tưởng, màu và quy tắc; không có bitmap bìa| IMG
  IMG -->|Ảnh PNG base64| WORK
  BRAND --> WORK
  WORK --> RENDER
  BRAND --> RENDER
  RENDER --> QA
  QA -->|Crop minh họa + ý tưởng| VISION
  VISION -->|JSON pass/issues/confidence| WORK
  RENDER --> DISK
  WORK -->|Snapshot, kết quả QA, usage| DB
  WORK --> DISK
  API -->|Trạng thái job, ảnh, log| GUI
  DISK --> API
  GUI -->|Sửa 1 trường, expected_revision| API
  API -->|Dựng lại theo snapshot; không gọi model ảnh| RENDER
```

Tất cả trạng thái app và file chạy trên VPS. OpenAI giữ phần suy luận/sinh ảnh; OCR chạy bằng ONNX trên CPU, không cần GPU trên VPS. Key chỉ nằm ở môi trường máy chủ. Dữ liệu gửi ra ngoài gồm text bản đọc thử cho bước ý tưởng, prompt hình minh họa cho bước sinh ảnh, crop hình trong PNG bìa cho bước kiểm tra thị giác. Bìa mục tiêu hiện có không được đưa vào bất kỳ bước nào.

Snapshot brand gắn với từng bìa. Chỉnh chữ dùng snapshot hiện có; thao tác áp dụng brand là hành động rõ ràng để tạo phiên bản theo brand mới. Mỗi lần chỉnh đều lưu revision và hash từng lớp. File ảnh minh họa bất biến theo project.

Worker tuần tự; SQLite lưu job và kết quả, giới hạn 8 job chờ/đang chạy. Uvicorn phải chạy `--workers 1`. Khi restart, queued chạy tiếp; running được đánh dấu failed để không tự lặp lệnh API có thể đã tính phí. Bản nguyên mẫu không triển khai Redis/Celery, phân quyền theo cá nhân hay exactly-once ở nhà cung cấp.
