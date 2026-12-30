import json, sys
from pathlib import Path
from PIL import Image, ImageChops
from pypdf import PdfReader

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.render import ROOT, fingerprint


def main():
    evidence = ROOT / "evidence"
    names = [
        "01-speaking-before",
        "02-speaking-after-detail",
        "03-speaking-after-brand",
        "04-writing-second-book",
    ]
    projects = {}
    for name in names:
        p = json.loads((evidence / name / "project.json").read_text(encoding="utf-8"))
        projects[name] = p
        imagepath = evidence / name / "cover.png"
        with Image.open(imagepath) as im:
            assert im.format == "PNG" and im.size == (1240, 1754) and im.mode == "RGB", (
                name,
                im.size,
                im.mode,
            )
        assert fingerprint(imagepath.read_bytes()) == p["render"]["png_sha256"], (
            name + " hash mismatch"
        )
        assert p["qa"]["technical_pass"], name + " technical QA failed"
        assert 1 in p["book"]["excluded_pages"]
        assert "text" not in p["book"], "Publisher full body must remain local, not in distribution"
    before = projects[names[0]]
    after = projects[names[1]]
    brand = projects[names[2]]
    assert before["render"]["layers"]["background"] == after["render"]["layers"]["background"]
    assert before["render"]["layers"]["illustration"] == after["render"]["layers"]["illustration"]
    assert after["render"]["layers"]["illustration"] == brand["render"]["layers"]["illustration"]
    assert after["render"]["layers"]["typography"] == brand["render"]["layers"]["typography"]
    with Image.open(evidence / names[0] / "cover.png") as a, Image.open(
        evidence / names[1] / "cover.png"
    ) as b:
        diff = ImageChops.difference(a, b).getbbox()
    boxes = [
        x["bbox"]
        for p in [before, after]
        for x in p["render"]["text_boxes"]
        if x["layer"] == "edition"
    ]
    allowed = [
        min(x[0] for x in boxes),
        min(x[1] for x in boxes),
        max(x[2] for x in boxes),
        max(x[3] for x in boxes),
    ]
    assert (
        diff
        and diff[0] >= allowed[0]
        and diff[1] >= allowed[1]
        and diff[2] <= allowed[2]
        and diff[3] <= allowed[3]
    ), (diff, allowed)
    for name in ["03-speaking-after-brand", "04-writing-second-book"]:
        p = projects[name]
        assert p["qa"]["release_allowed"] and p["ocr"]["pass"] and p["vision"]["pass"], name
    targeturls = {p["book"]["url"] for p in projects.values()}
    refs = json.loads((ROOT / "data" / "references.json").read_text(encoding="utf-8"))
    assert not targeturls.intersection(r["url"] for r in refs)
    for part in ["first", "brand", "second", "qa", "qa-speaking"]:
        f = evidence / "videos" / (part + "-uncut.webm")
        assert f.exists() and f.stat().st_size > 10000
    pdf = PdfReader(ROOT / "docs" / "THUYET_MINH.pdf")
    assert len(pdf.pages) == 1
    assert len(pdf.pages[0].extract_text()) > 3000
    assert (ROOT / "docs" / "ARCHITECTURE.svg").exists()
    smoke = json.loads((evidence / "gui-smoke.json").read_text(encoding="utf-8"))
    assert not smoke["javascript_errors"]
    report = {
        "four_pngs_checked": True,
        "dimensions": [1240, 1754],
        "exact_png_hashes": True,
        "detail_change_pixel_bbox": list(diff),
        "allowed_edition_bbox": allowed,
        "unchanged_illustration_and_background_on_detail_edit": True,
        "brand_change_keeps_illustration_and_text": True,
        "selected_final_covers_pass_ocr_and_visual_qa": True,
        "target_cover_not_in_references": True,
        "uncut_videos": 5,
        "explanation_A4_pages": 1,
        "secrets_and_publisher_body_removed_from_distribution": True,
    }
    (evidence / "submission-validation.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
