"""Deterministic independent layers; every exported pixel comes from this renderer."""

from pathlib import Path
import hashlib, json, math
from PIL import Image, ImageDraw, ImageFont, ImageColor

ROOT = Path(__file__).resolve().parents[1]


def read_brand():
    return json.loads((ROOT / "brand" / "brand.json").read_text(encoding="utf-8"))


def fingerprint(value):
    if isinstance(value, bytes):
        return hashlib.sha256(value).hexdigest()
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()


def luminance(color):
    rgb = ImageColor.getrgb(color) if isinstance(color, str) else color
    values = [v / 255 for v in rgb[:3]]
    values = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values]
    return sum(v * w for v, w in zip(values, [0.2126, 0.7152, 0.0722]))


def contrast(a, b):
    la, lb = sorted([luminance(a), luminance(b)])
    return (lb + 0.05) / (la + 0.05)


def font(brand, bold, size):
    return ImageFont.truetype(
        str(ROOT / "assets" / "fonts" / brand["font_bold" if bold else "font_regular"]), int(size)
    )


def wrap(draw, text, face, width):
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            candidate = (line + " " + word).strip()
            if draw.textlength(candidate, font=face) > width and line:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    return lines


def gradient(brand, palette):
    w, h = brand["width"], brand["height"]
    top = ImageColor.getrgb(palette["top"])
    bottom = ImageColor.getrgb(palette["bottom"])
    strip = Image.new("RGB", (1, h))
    pixels = []
    for y in range(h):
        t = y / max(1, h - 1)
        pixels.append(tuple(round(a * (1 - t) + b * t) for a, b in zip(top, bottom)))
    strip.putdata(pixels)
    return strip.resize((w, h)).convert("RGBA")


def render(project, art_path, output_path, brand=None):
    brand = brand or read_brand()
    w, h = brand["width"], brand["height"]
    margin = brand["safe_margin"]
    category = project["book"]["category"]
    palette = dict(brand["palettes"][category])
    palette.update(project.get("palette_override", {}))
    image = gradient(brand, palette)
    layers = {"background": fingerprint({"palette": palette, "size": [w, h]})}
    art_layer = Image.new("RGBA", (w, h))
    layout = project.get("layout", {})
    ay = int(layout.get("art_y", brand["art_y"]))
    ah = int(layout.get("art_height", brand["art_height"]))
    ax = int(layout.get("art_x", 0))
    aw = int(layout.get("art_width", w))
    if art_path and Path(art_path).exists():
        art = Image.open(art_path).convert("RGBA")
        # Fit whole illustration rather than cropping important objects.
        art.thumbnail((aw, ah), Image.Resampling.LANCZOS)
        # Soft boundary for opaque API art; transparent art is kept as-is.
        if art.getextrema()[3] == (255, 255):
            mask = Image.new("L", art.size, 255)
            if project.get("renderer_version", 1) >= 2:
                # Deterministic soft matte on all edges; scene padding stays intact.
                xs = [min(1, x / 85, (art.width - 1 - x) / 85) for x in range(art.width)]
                pixels = []
                for yy in range(art.height):
                    yf = min(1, yy / 100, (art.height - 1 - yy) / 65)
                    pixels.extend(round(255 * max(0, min(xf, yf))) for xf in xs)
                mask.putdata(pixels)
            else:
                md = ImageDraw.Draw(mask)
                for y in range(min(100, art.height)):
                    md.line((0, y, art.width, y), fill=int(255 * y / 100))
            art.putalpha(mask)
        art_layer.alpha_composite(art, (ax + (aw - art.width) // 2, ay + (ah - art.height) // 2))
    image = Image.alpha_composite(image, art_layer)
    layers["illustration"] = fingerprint(art_layer.tobytes())
    text_layer = Image.new("RGBA", (w, h))
    draw = ImageDraw.Draw(text_layer)
    text_color = project.get("text_color", brand["text_color"])
    x = int(layout.get("text_x", margin))
    y = int(layout.get("title_y", 258))
    text_boxes = []

    def paint(label, text, tx, ty, size, bold=False, max_width=None):
        face = font(brand, bold, size)
        lines = wrap(draw, text, face, max_width or (w - margin - tx))
        lineh = int(size * 1.24)
        for i, line in enumerate(lines):
            draw.text((tx, ty + i * lineh), line, font=face, fill=text_color, anchor="lt")
            box = draw.textbbox((tx, ty + i * lineh), line, font=face, anchor="lt")
            text_boxes.append(dict(layer=label, text=line, bbox=list(box), size=size))
        return ty + lineh * len(lines)

    logo_y = 146
    logo_path = ROOT / "assets" / brand["logo_asset"] if brand.get("logo_asset") else None
    if logo_path and logo_path.is_file():
        logo = Image.open(logo_path).convert("RGBA")
        logo.thumbnail((400, 64))
        text_layer.alpha_composite(logo, (margin, logo_y))
        text_boxes.append(
            dict(
                layer="logo",
                text="[logo asset]",
                bbox=[margin, logo_y, margin + logo.width, logo_y + logo.height],
                size=38,
            )
        )
    else:
        paint("logo", brand["wordmark"], margin, logo_y, brand["logo_size"], True)
    y = paint("title", project["book"]["title"], x, y, brand["title_size"], True)
    y = paint("subtitle", project["book"]["subtitle"], x, y + 18, brand["subtitle_size"])
    y = paint("edition", project["book"]["edition"], x, y + 24, brand["edition_size"])
    image = Image.alpha_composite(image, text_layer)
    layers["typography"] = fingerprint(text_layer.tobytes())
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Force opaque RGB PNG, standard raster dimensions, no hand editing.
    image.convert("RGB").save(output_path, format="PNG", dpi=(150, 150))
    return {
        "layers": layers,
        "text_boxes": text_boxes,
        "palette": palette,
        "text_color": text_color,
        "width": w,
        "height": h,
        "art_bbox": [ax, ay, ax + aw, ay + ah],
        "brand_version": brand["version"],
        "brand_sha256": fingerprint(brand),
        "png_sha256": fingerprint(output_path.read_bytes()),
    }


def check_quality(project, metadata, brand=None):
    brand = brand or read_brand()
    w, h = metadata["width"], metadata["height"]
    checks = []

    def add(code, label, passed, measured, threshold):
        checks.append(
            dict(
                code=code, label=label, passed=bool(passed), measured=measured, threshold=threshold
            )
        )

    ratio = w / h
    expected = project["book"].get("original_ratio", 2481 / 3508)
    add(
        "dimensions",
        "PNG dọc, cạnh ngắn ≥ 1240 px",
        w < h and min(w, h) >= 1240,
        [w, h],
        ">=1240 px, portrait",
    )
    add(
        "ratio",
        "Tỷ lệ theo bìa tham chiếu",
        abs(ratio - expected) < 0.002,
        round(ratio, 5),
        f"{expected:.5f} ± 0.002",
    )
    boxes = metadata["text_boxes"]
    m = brand["safe_margin"]
    bad = [
        b["layer"]
        for b in boxes
        if b["bbox"][0] < m or b["bbox"][2] > w - m or b["bbox"][1] < m or b["bbox"][3] > h - m
    ]
    add(
        "safe_area",
        "Chữ nằm trọn trong vùng an toàn",
        not bad,
        bad or "Tất cả nằm trong lề",
        f"{m} px",
    )
    overlaps = []
    for i, a in enumerate(boxes):
        for b in boxes[i + 1 :]:
            aa, bb = a["bbox"], b["bbox"]
            if min(aa[2], bb[2]) > max(aa[0], bb[0]) and min(aa[3], bb[3]) > max(aa[1], bb[1]):
                overlaps.append([a["layer"], b["layer"]])
    add("text_overlap", "Các dòng chữ không chồng lấn", not overlaps, overlaps or 0, 0)
    # Actual gradient luminance UNDER every text bounding box; art overlap blocks release.
    palette = metadata["palette"]
    t = ImageColor.getrgb(palette["top"])
    b = ImageColor.getrgb(palette["bottom"])
    ratios = []
    for box in boxes:
        for yy in (max(0, box["bbox"][1]), min(h - 1, box["bbox"][3])):
            f = yy / (h - 1)
            c = tuple(round(a * (1 - f) + z * f) for a, z in zip(t, b))
            ratios.append(contrast(metadata["text_color"], c))
    worst = min(ratios) if ratios else 0
    add(
        "contrast",
        "Độ tương phản chữ tối thiểu",
        worst >= brand["min_contrast"],
        round(worst, 2),
        brand["min_contrast"],
    )
    minsize = min((b["size"] for b in boxes), default=0)
    add(
        "font_size",
        "Cỡ chữ tối thiểu",
        minsize >= brand["min_font_size"],
        minsize,
        brand["min_font_size"],
    )
    art = metadata["art_bbox"]
    badart = [
        b["layer"]
        for b in boxes
        if min(art[2], b["bbox"][2]) > max(art[0], b["bbox"][0])
        and min(art[3], b["bbox"][3]) > max(art[1], b["bbox"][1])
    ]
    add("art_text", "Vùng hình không đè vùng chữ", not badart, badart or 0, 0)
    add(
        "required_text",
        "Đủ tiêu đề, tên bộ và kỳ phát hành",
        all(project["book"].get(k, "").strip() for k in ["title", "subtitle", "edition"]),
        {k: project["book"].get(k) for k in ["title", "subtitle", "edition"]},
        "Không rỗng",
    )
    add(
        "source",
        "Có nguồn nội dung và trang bìa đã loại",
        bool(project["book"].get("text", "").strip())
        and 1 in project["book"].get("excluded_pages", []),
        project["book"].get("source_url", project["book"].get("url", "Nội dung nhập")),
        "Nội dung có provenance, không có trang 1",
    )
    return {
        "technical_pass": all(c["passed"] for c in checks),
        "checks": checks,
        "release_allowed": False,
        "reason": "Cần thêm kiểm tra hình ảnh độc lập. Kiểm tra kỹ thuật không chứng minh hình không lỗi.",
    }
