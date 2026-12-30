"""Generate a strict one-page A4 explanation and a standalone system diagram."""

import base64, html, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.render import ROOT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, KeepTogether
from pypdf import PdfReader


def explanation():
    costs = json.loads((ROOT / "evidence" / "costs.json").read_text(encoding="utf-8"))
    avg = costs["estimated_per_generated_illustration_including_logged_analysis_and_review_usd"]
    selected = costs["estimated_per_two_selected_books_including_rejected_trial_usd"]
    sections = [
        (
            "1. Người dùng và hình thức sản phẩm",
            "Biên tập viên phụ trách sách định kỳ của ZIM dùng một web app: chọn bản đọc thử, xem nội dung, tạo phương án, sửa chi tiết, kiểm tra và tải PNG. Công việc chuyển từ viết brief rồi chờ designer sang kiểm tra nguồn và lựa chọn phương án. Web app không yêu cầu biết phần mềm đồ họa; plugin Figma bị loại vì chưa có bằng chứng cả đội dùng Figma. Key được người quản trị đặt một lần trên máy chủ, người biên tập thao tác trên GUI.",
        ),
        (
            "2. Quyết định thiết kế quan trọng nhất",
            "Tách AI minh họa khỏi typography và nền. Model tạo một cảnh có ý tưởng; Pillow dựng chữ thật bằng font, theo các lớp bất biến. Sửa kỳ phát hành chỉ đổi lớp chữ; đổi palette chỉ đổi nền, được chứng minh bằng hash và pixel. Loại phương án sinh nguyên tấm bìa vì chữ khó bảo đảm đúng và mỗi lần sửa có thể làm trôi bố cục. Mỗi revision giữ snapshot nhận diện; thay đổi brand chỉ tác động khi tạo mới hoặc bấm áp dụng.",
        ),
        (
            "3. Quy luật nhận diện và bằng chứng cụ thể",
            "Trên Writing Task 1 05/2026 và 06/2026, Writing Task 2 04/2026, Speaking 05/2026: màu phân biệt dòng kỹ năng, còn tháng là một trường chữ riêng; đổi chủ đề hình không làm đổi khung phân cấp wordmark → IELTS đậm → tên bộ → tháng. Khoảng thở phía trên dành cho chữ, cảnh isometric nằm dưới. Hệ thống mã hóa điều này trong một hồ sơ brand có palette, font, logo và lề. Đây là suy luận từ mẫu, không giả định đã có brand manual chính thức. Không dùng bìa hai sách mục tiêu.",
        ),
        (
            "4. Rủi ro hàng tháng và ưu tiên một tuần tiếp theo",
            "Rủi ro lớn là lấy phần giới thiệu chung làm ý tưởng, sai kỳ phát hành và QA thị giác chặn sai/bỏ sót. Một phương án generic đã bị chặn do evidence không khớp; planner sau đó bỏ phần giới thiệu và chọn ID từ đoạn trích có thật. Hai lần AI đọc sai chữ đúng được giữ log; bản cuối tách OCR CPU khỏi QA minh họa. Bộ 7 ca tổng hợp có 1 false accept và 1 false reject của hard QA, không phải benchmark pipeline. Nếu có một tuần: tạo tập ảnh lỗi gán nhãn độc lập, đo/hiệu chỉnh cổng và OCR đa font trước khi tự phát hành không duyệt tay.",
        ),
        (
            "5. Chạy trên một VPS và xử lý sự cố",
            "Đề xuất 2 vCPU, 4 GB RAM, 20 GB SSD, không GPU; cần đo tải để chốt. VPS chạy GUI/FastAPI, một worker, Pillow, OCR ONNX và SQLite WAL; OpenAI chạy suy luận/sinh ảnh bên ngoài. Queue lưu bền tối đa 8 job, chạy tuần tự; yêu cầu trùng có idempotency, sửa có kiểm tra revision. Restart tiếp tục job đang chờ, đánh dấu job đang chạy là failed để tránh gọi API tính phí hai lần; giữ PNG/log đã lưu. Docker có volume, restart policy; Caddy HTTPS + xác thực là cấu hình đề xuất, chưa deploy/benchmark cloud. Sao lưu SQLite bằng backup API.",
        ),
        (
            "6. Chi phí, sử dụng AI và phần chưa làm",
            f"Từ usage đã lưu và giả định giá Standard: khoảng ${avg:.3f}/minh họa sinh ra; khoảng ${selected:.3f}/bìa được chọn nếu phân bổ cả phương án bị loại và các lần kiểm tra lại. Đây là ước tính, không phải hóa đơn; chưa tính thuế/VPS/Codex, log legacy có thể thiếu một số lượt review. Codex hỗ trợ code, prompt, test và tài liệu; GPT-4.1 mini tìm ý tưởng/QA, GPT Image 2 tạo hình, RapidOCR đọc chữ cục bộ. Chưa làm inpainting vật thể, OCR scan/đa ngôn ngữ có benchmark, tài khoản theo người dùng và file in CMYK/gáy/bleed; không tính các mô tả đó là tính năng đã có.",
        ),
    ]
    fonts = ROOT / "assets" / "fonts"
    pdfmetrics.registerFont(TTFont("Be", str(fonts / "BeVietnamPro-Regular.ttf")))
    pdfmetrics.registerFont(TTFont("BeBold", str(fonts / "BeVietnamPro-Bold.ttf")))
    title = ParagraphStyle(
        "title",
        fontName="BeBold",
        fontSize=18,
        leading=23,
        textColor=colors.HexColor("#303B2C"),
        spaceAfter=7,
    )
    sub = ParagraphStyle(
        "sub",
        fontName="Be",
        fontSize=8,
        leading=12,
        textColor=colors.HexColor("#87927D"),
        spaceAfter=13,
    )
    heading = ParagraphStyle(
        "heading",
        fontName="BeBold",
        fontSize=9.3,
        leading=13,
        textColor=colors.HexColor("#A64B38"),
        spaceBefore=8,
        spaceAfter=4,
    )
    body = ParagraphStyle(
        "body", fontName="Be", fontSize=8.9, leading=13.1, textColor=colors.HexColor("#3E4739")
    )
    target = ROOT / "docs" / "THUYET_MINH.pdf"
    doc = SimpleDocTemplate(
        str(target),
        pagesize=A4,
        rightMargin=36,
        leftMargin=36,
        topMargin=30,
        bottomMargin=28,
        title="ZIM Cover Studio - Thuyết minh giải pháp",
        author="ZIM Cover Studio",
    )
    story = [
        Paragraph("ZIM Cover Studio", title),
        Paragraph("THUYẾT MINH GIẢI PHÁP  /  AI ENGINEER EXAM  /  30.12.2026", sub),
    ]
    for name, text in sections:
        story.append(
            KeepTogether(
                [Paragraph(html.escape(name), heading), Paragraph(html.escape(text), body)]
            )
        )

    def footer(canvas, doc):
        canvas.setFont("Be", 6.8)
        canvas.setFillColor(colors.HexColor("#929C87"))
        canvas.drawString(
            36,
            16,
            "Mã nguồn, sơ đồ, số đo, prompt và video: xem README và thư mục evidence trong repo.",
        )
        canvas.drawRightString(A4[0] - 36, 16, "1 / 1")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    count = len(PdfReader(target).pages)
    if count != 1:
        raise RuntimeError(f"Explanation must be one A4 page; got {count}")
    md = "# ZIM Cover Studio - Thuyết minh giải pháp\n\n" + "\n\n".join(
        "## " + h + "\n\n" + p for h, p in sections
    )
    (ROOT / "docs" / "THUYET_MINH.md").write_text(md, encoding="utf-8")
    print("Explanation: exactly", count, "A4 page.")


def diagram():
    encoded = base64.b64encode(
        (ROOT / "assets" / "fonts" / "BeVietnamPro-Regular.ttf").read_bytes()
    ).decode()
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="850" viewBox="0 0 1440 850"><defs><style>@font-face{{font-family:Be;src:url(data:font/ttf;base64,{encoded})}}text{{font-family:Be,sans-serif}}</style><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8" fill="none" stroke="#8b9a7d" stroke-width="1.5"/></marker></defs><rect width="1440" height="850" fill="#f7f7f1"/>'
    ]

    def text(x, y, t, size=16, fill="#647457"):
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}">{html.escape(t)}</text>'
        )

    def box(x, y, w, h, title, lines, fill="#ffffff", stroke="#dce2d3"):
        parts.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}"/>'
        )
        text(x + 17, y + 29, title, 17, "#34462b")
        for i, line in enumerate(lines):
            text(x + 17, y + 54 + i * 22, line, 12)

    def arrow(path, label=None, lx=0, ly=0):
        parts.append(
            f'<path d="{path}" stroke="#8b9a7d" stroke-width="1.7" fill="none" marker-end="url(#arrow)"/>'
        )
        if label:
            text(lx, ly, label, 11, "#8b9a7d")

    text(42, 57, "ZIM Cover Studio", 30, "#303d28")
    text(42, 88, "Luồng dữ liệu, ranh giới máy chủ và dịch vụ bên ngoài", 16)
    parts.append(
        '<rect x="320" y="170" width="760" height="550" rx="20" fill="#eef2e7" stroke="#ccd6bf"/>'
    )
    text(341, 150, "MỘT VPS · CPU · MỘT PROCESS API / MỘT WORKER", 13)
    text(1140, 150, "DỊCH VỤ BÊN NGOÀI", 13)
    box(
        40,
        215,
        220,
        190,
        "Trình duyệt GUI",
        ["Nội dung và nguồn", "Trạng thái job", "Chỉnh chi tiết / brand", "Xem QA / tải PNG"],
    )
    box(360, 215, 210, 100, "FastAPI + pypdf", ["Upload / trích text", "Loại trang 1 (bìa)"])
    box(620, 215, 210, 100, "SQLite WAL", ["Queue tối đa 8 job", "Revision + audit event"])
    box(850, 215, 190, 100, "Brand profile", ["Logo / font / palette", "Snapshot mỗi phiên bản"])
    box(620, 375, 210, 100, "Worker tuần tự", ["Ý tưởng → ảnh → QA", "Không tự retry API ảnh"])
    box(360, 535, 210, 100, "Pillow renderer", ["Nền / hình / chữ riêng", "PNG 1240 × 1754"])
    box(620, 535, 210, 100, "QA + OCR CPU", ["BBox / tương phản", "RapidOCR đọc lại chữ"])
    box(850, 535, 190, 100, "Volume bền vững", ["PNG + minh họa gốc", "Snapshot + log prompt"])
    box(
        1140,
        215,
        250,
        90,
        "ZIM / bản đọc thử",
        ["URL cố định · nội dung công khai"],
        "#fffaf3",
        "#ead8bc",
    )
    box(1140, 345, 250, 90, "OpenAI · text", ["Ý tưởng + ID dẫn chứng"], "#fff2eb", "#e7c4b5")
    box(1140, 475, 250, 90, "OpenAI · image", ["Chỉ tạo hình minh họa"], "#fff2eb", "#e7c4b5")
    box(1140, 605, 250, 90, "OpenAI · vision", ["Chỉ kiểm tra crop hình"], "#fff2eb", "#e7c4b5")
    arrow("M260,265 H360", "PDF / JSON", 270, 250)
    arrow("M570,265 H620")
    arrow("M725,315 V375", "Nhận job", 737, 350)
    arrow("M945,315 V350 H830 V410")
    arrow("M1140,260 H1100 V185 H470 V215", "PDF → text, không gửi bìa", 680, 179)
    arrow("M830,400 H1115 V390 H1140", "Text nội dung", 892, 390)
    arrow("M830,445 H1100 V520 H1140", "Prompt minh họa", 892, 463)
    arrow("M620,430 H595 V585 H570")
    arrow("M465,315 V535", "Sửa trường: dựng lại", 377, 495)
    arrow("M570,585 H620")
    arrow("M830,585 H850")
    arrow("M725,635 V675 H1120 V650 H1140", "PNG crop + ý tưởng", 875, 667)
    text(
        345,
        697,
        "Các mũi tên API bên ngoài có phản hồi JSON / PNG về worker; usage và kết quả được lưu.",
        11,
    )
    text(42, 776, "CỔNG XUẤT BẢN", 13, "#a75d42")
    text(
        42,
        805,
        "Kỹ thuật đạt  +  dẫn chứng đúng  +  OCR khớp  +  AI kiểm tra minh họa đạt. Thiếu một điều kiện: chỉ tải bản nháp.",
        15,
    )
    target = ROOT / "docs" / "ARCHITECTURE.svg"
    target.write_text("".join(parts) + "</svg>", encoding="utf-8")
    print("Standalone architecture SVG saved.")


if __name__ == "__main__":
    explanation()
    diagram()
