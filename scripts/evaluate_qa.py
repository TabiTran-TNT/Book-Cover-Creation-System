"""Controlled fault injection with explicit scope and mistakes, not benchmark claims."""

import copy, json, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw
from app.render import ROOT, render, check_quality, read_brand


def main():
    out = ROOT / "evidence" / "qa"
    out.mkdir(parents=True, exist_ok=True)
    book = json.loads((ROOT / "data" / "speaking-june-2026.json").read_text(encoding="utf-8"))
    book["text"] = "Nội dung fixture tổng hợp để kiểm tra hình học và chất lượng chữ."
    p = {
        "id": "qa",
        "revision": 1,
        "book": book,
        "layout": {},
        "concept": {"evidence_verified": True},
    }
    b = read_brand()
    with tempfile.TemporaryDirectory() as td:
        art = Path(td) / "art.png"
        im = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        # Deliberately synthetic QA fixture, not a submitted illustration.
        d.rounded_rectangle((180, 280, 820, 750), radius=60, fill="#D7B58D")
        d.ellipse((400, 120, 620, 340), fill="#FFDDAC")
        im.save(art)
        cases = []

        def case(name, change, acceptable, reason):
            item = copy.deepcopy(p)
            change(item)
            metadata = render(item, art, out / (name + ".png"), b)
            qa = check_quality(item, metadata, b)
            cases.append(
                {
                    "case": name,
                    "ground_truth_acceptable": acceptable,
                    "technical_predicted_acceptable": qa["technical_pass"],
                    "reason_for_ground_truth": reason,
                    "checks": qa["checks"],
                }
            )

        case(
            "01-valid",
            lambda p: None,
            True,
            "Đủ chữ, tương phản cao, không tràn; fixture hợp lệ trong phạm vi hình học.",
        )
        case(
            "02-low-contrast",
            lambda p: p.update(text_color="#9C4520"),
            False,
            "Đổi màu chữ gần màu nền, chữ khó đọc.",
        )
        case(
            "03-long-unbroken-title",
            lambda p: p["book"].update(title="UNBREAKABLETITLE" * 6),
            False,
            "Từ quá dài tràn khỏi bìa.",
        )
        case(
            "04-missing-edition",
            lambda p: p["book"].update(edition=""),
            False,
            "Thiếu kỳ phát hành bắt buộc.",
        )
        case(
            "05-art-under-text",
            lambda p: p["layout"].update(art_y=640),
            False,
            "Minh họa xâm phạm khối chữ.",
        )
        case(
            "06-readable-outside-brand-margin",
            lambda p: p["layout"].update(text_x=110),
            True,
            "Vẫn đọc rõ, chỉ lệch 2 px so với lề thương hiệu; false positive nếu chỉ xét khả năng đọc.",
        )
        # Same geometry, but deliberately corrupted semantic content in artwork: hard checks cannot see it.
        Image.new("RGBA", (1024, 1024), (0, 0, 0, 0)).save(art)
        case(
            "07-invisible-illustration",
            lambda p: None,
            False,
            "Không có hình minh họa. Bộ kiểm tra kỹ thuật chỉ thấy bbox, không thấy ngữ nghĩa pixel.",
        )
    tp = sum(
        not c["ground_truth_acceptable"] and not c["technical_predicted_acceptable"] for c in cases
    )
    fp = sum(
        c["ground_truth_acceptable"] and not c["technical_predicted_acceptable"] for c in cases
    )
    fn = sum(
        not c["ground_truth_acceptable"] and c["technical_predicted_acceptable"] for c in cases
    )
    tn = sum(c["ground_truth_acceptable"] and c["technical_predicted_acceptable"] for c in cases)
    report = {
        "scope": "7 ca tổng hợp có gán nhãn theo mục tiêu dễ đọc/hoàn chỉnh. Không phải benchmark ảnh thực; không dùng API trong phép đo này.",
        "condition": "Thông tin bắt buộc dễ đọc và không mất; hình minh họa phải hiện diện.",
        "confusion_matrix": {
            "true_reject": tp,
            "false_reject": fp,
            "false_accept": fn,
            "true_accept": tn,
        },
        "precision_reject": tp / (tp + fp) if tp + fp else 0,
        "recall_reject": tp / (tp + fn) if tp + fn else 0,
        "release_policy": "Fail closed: technical AND evidence AND independent CPU OCR AND illustration visual review. Chưa kiểm chứng tỷ lệ lỗi của cả pipeline trên tập ảnh thực.",
        "cases": cases,
    }
    (out / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps({k: v for k, v in report.items() if k != "cases"}, ensure_ascii=True, indent=2)
    )


if __name__ == "__main__":
    main()
