"""Collect public read samples. Target cover pages NEVER enter model input."""

import json, re, hashlib
from pathlib import Path
import requests
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
BOOKS = [
    (
        "speaking-june-2026",
        "ielts-speaking-tests-analysis-june-2026-tong-hop-va-giai-de-thi-ielts-speaking-thang-062026",
        "IELTS",
        "Speaking Tests\nAnalysis",
        "06–2026",
        "speaking",
    ),
    (
        "writing-may-2026",
        "ielts-writing-task-2-analysis-may-2026-tong-hop-va-giai-de-thi-ielts-writing-task-2-thang-052026",
        "IELTS",
        "Writing Task 2\nAnalysis",
        "05–2026",
        "writing",
    ),
]
session = requests.Session()
manifest = []
for slug, path, title, subtitle, edition, category in BOOKS:
    url = "https://zim.vn/sach/" + path
    html = session.get(url, timeout=45)
    html.raise_for_status()
    matches = list(dict.fromkeys(re.findall(r'"path":"([^" ]+\.pdf)"', html.text)))
    if not matches:
        raise RuntimeError(f"No read sample found: {url}")
    sample_url = "https://media.zim.vn/" + matches[0]
    pdf = session.get(sample_url, timeout=60)
    pdf.raise_for_status()
    raw = DATA / (slug + ".pdf")
    raw.write_bytes(pdf.content)
    reader = PdfReader(raw)
    # Do not rasterize, feed, copy or use the first page; text from interior only.
    pages = [
        {"page": i + 1, "text": page.extract_text() or ""}
        for i, page in enumerate(reader.pages)
        if i >= 1
    ]
    text = "\n\n".join(f'[Trang {p["page"]}]\n{p["text"]}' for p in pages)
    (DATA / (slug + ".txt")).write_text(text, encoding="utf-8")
    book = dict(
        id=slug,
        url=url,
        sample_url=sample_url,
        title=title,
        subtitle=subtitle,
        edition=edition,
        category=category,
        source_pages=len(reader.pages),
        excluded_pages=[1],
        text=text,
        source_sha256=hashlib.sha256(pdf.content).hexdigest(),
        references_exclude=[url],
    )
    metadata = {k: v for k, v in book.items() if k != "text"}
    (DATA / (slug + ".json")).write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    manifest.append({k: v for k, v in book.items() if k != "text"})
    # Original downloaded sample is not part of the submission or app input.
    raw.unlink()
    print(slug, len(reader.pages), "pages;", len(text), "characters; cover excluded")
(DATA / "sources.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
)

# Brand references: different titles from BOTH demonstration targets.
ref_slugs = [
    "ielts-writing-task-1-analysis-june-2026-tong-hop-va-giai-de-thi-ielts-writing-task-1-thang-062026",
    "ielts-writing-task-1-analysis-may-2026-tong-hop-va-giai-de-thi-ielts-writing-task-1-thang-052026",
    "ielts-writing-task-2-analysis-april-2026-tong-hop-va-giai-de-thi-ielts-writing-task-2-thang-042026",
    "ielts-speaking-tests-analysis-may-2026-tong-hop-va-giai-de-thi-ielts-speaking-thang-052026",
]
refs = []
for index, path in enumerate(ref_slugs):
    url = "https://zim.vn/sach/" + path
    html = session.get(url, timeout=40)
    html.raise_for_status()
    # Product og:image rather than arbitrary unrelated image in page chrome.
    match = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html.text)
    if not match:
        match = re.search(r'<meta[^>]+content="([^"]+)"[^>]+property="og:image"', html.text)
    if match:
        image_url = match[1].replace("&amp;", "&")
        response = session.get(image_url, timeout=40)
        response.raise_for_status()
        out = ROOT / "assets" / f"reference-{index+1}.png"
        out.write_bytes(response.content)
        refs.append(
            dict(
                id=f"ref-{index+1}", url=url, image_url=image_url, asset=f"reference-{index+1}.png"
            )
        )
(DATA / "references.json").write_text(
    json.dumps(refs, ensure_ascii=False, indent=2), encoding="utf-8"
)

# Open font, with redistribution license.
base = "https://raw.githubusercontent.com/google/fonts/main/ofl/bevietnampro/"
for name in ["BeVietnamPro-Regular.ttf", "BeVietnamPro-Bold.ttf", "OFL.txt"]:
    r = session.get(base + name, timeout=40)
    r.raise_for_status()
    (ROOT / "assets" / "fonts" / name).write_bytes(r.content)
print("Saved sources, unrelated reference covers and OFL fonts.")
