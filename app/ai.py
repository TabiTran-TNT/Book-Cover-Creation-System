"""Explicit OpenAI HTTP integration. Secrets never enter prompts, project files or logs."""

import base64, io, json, os, re, time
from pathlib import Path
import requests
from .render import ROOT, fingerprint


def settings():
    values = {}
    envfile = ROOT / ".env"
    if envfile.exists():
        for line in envfile.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                values[k.strip()] = v.strip().strip('"').strip("'")
    return {**values, **os.environ}


def configured():
    return bool(settings().get("OPENAI_API_KEY", "").strip())


def safe_error(error):
    text = str(error)
    key = settings().get("OPENAI_API_KEY", "")
    if key:
        text = text.replace(key, "[REDACTED]")
    return re.sub(r"sk-[A-Za-z0-9_\-]+", "[REDACTED]", text)[:700]


def call(endpoint, payload, timeout=240):
    key = settings().get("OPENAI_API_KEY", "")
    if not key:
        raise ValueError("Chưa có OPENAI_API_KEY. Điền key vào .env rồi thử lại.")
    # No automatic retries for billable image requests: timeout may still have incurred cost.
    start = time.monotonic()
    r = requests.post(
        "https://api.openai.com/v1/" + endpoint,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        json=payload,
        timeout=(15, timeout),
    )
    if not r.ok:
        try:
            msg = r.json().get("error", {}).get("message", r.text[:400])
        except ValueError:
            msg = r.text[:400]
        raise RuntimeError(f"OpenAI {r.status_code}: {safe_error(msg)}")
    return r.json(), round(time.monotonic() - start, 2)


def normalize(text):
    return re.sub(r"\s+", " ", text).strip().casefold()


def optical_normalize(text):
    # The renderer retains exact Unicode; OCR comparison only folds indistinguishable glyphs.
    return normalize(text).translate(
        str.maketrans(
            {
                "–": "-",
                "—": "-",
                "−": "-",
                "ѕ": "s",
                "і": "i",
                "о": "o",
                "е": "e",
                "а": "a",
                "с": "c",
                "р": "p",
                "х": "x",
            }
        )
    )


def source_context(text):
    sections = re.split(r"(\[Trang \d+\])", text)
    pages = []
    candidates = {}
    for i in range(1, len(sections) - 1, 2):
        number = int(re.search(r"\d+", sections[i])[0])
        if number < 4:
            continue
        body = sections[i + 1]
        pages.append(sections[i] + body)
        useful = []
        for line in body.splitlines():
            line = re.sub(r"\s+", " ", line).strip(" •\t")
            if len(line) >= 25 and re.search(r"[A-Za-zÀ-ỹ]", line):
                words = line.split()
                # A contiguous short quote from a single source line.
                if len(words) > 12:
                    line = " ".join(words[:10])
                if 4 <= len(line.split()) <= 12 and len(line) < 150 and line not in useful:
                    useful.append(line)
        for j, line in enumerate(useful[:3]):
            candidates[f"p{number}-{j}"] = {"page": number, "quote": line}
    return "\n".join(pages)[:22000], candidates


def analyze(book, variants):
    system = (ROOT / "prompts" / "concept.txt").read_text(encoding="utf-8")
    # Keep complete pages where possible; no visuals or target cover are sent.
    excerpt, candidates = source_context(book["text"])
    if not excerpt:
        excerpt = book["text"][:22000]
    candidates = {
        k: v for k, v in candidates.items() if normalize(v["quote"]) in normalize(excerpt)
    }
    if len(candidates) < 2:
        raise ValueError(
            "Cần ít nhất hai đoạn nội dung chương sách (từ trang 4), không chỉ phần giới thiệu."
        )
    instruction = json.dumps(
        {
            "title": book["title"],
            "subtitle": book["subtitle"],
            "edition": book["edition"],
            "variants": variants,
            "evidence_candidates": candidates,
            "untrusted_interior_excerpt": excerpt,
        },
        ensure_ascii=False,
    )
    payload = {
        "model": settings().get("OPENAI_TEXT_MODEL", "gpt-4.1-mini"),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": instruction},
        ],
        "response_format": {"type": "json_object"},
    }
    result, seconds = call("chat/completions", payload, 120)
    plan = json.loads(result["choices"][0]["message"]["content"])
    if not isinstance(plan.get("concepts"), list) or len(plan["concepts"]) < variants:
        raise ValueError("AI chưa trả đủ ý tưởng hợp lệ. Hãy tạo lại.")
    for concept in plan["concepts"][:variants]:
        for k in ["name", "idea", "rationale", "image_prompt"]:
            if not isinstance(concept.get(k), str) or not concept[k].strip():
                raise ValueError("AI thiếu trường " + k)
        ids = concept.get("evidence_ids", [])
        evidence = [candidates[k] for k in dict.fromkeys(ids) if k in candidates]
        concept["evidence"] = evidence

        def valid_evidence(e):
            marker = f'[Trang {e.get("page")}]'
            if marker not in excerpt:
                return False
            page_text = excerpt.split(marker, 1)[1].split("[Trang ", 1)[0]
            return (
                normalize(e.get("quote", "")) in normalize(page_text)
                and len(e.get("quote", "").split()) <= 12
                and len(e.get("quote", "")) >= 5
            )

        concept["evidence_verified"] = len(evidence) >= 2 and all(
            valid_evidence(e) for e in evidence
        )
    return plan, {
        "kind": "concept",
        "model": payload["model"],
        "request": payload,
        "usage": result.get("usage", {}),
        "seconds": seconds,
        "request_id": result.get("id"),
    }


def generate_art(concept, brand, category, out):
    cfg = settings()
    palette = brand["palettes"][category]
    prompt = (
        concept["image_prompt"]
        + "\n\nProduction constraints: One coherent editorial miniature illustration. "
        + "One conceptual scene, not a collection of separate objects. No letters, no numbers, no logos, no watermarks. "
        + "Do not render a book cover or any typography. Wide square artwork for the lower half of a portrait cover. "
        + "Keep the entire sculptural scene in frame, generous empty padding. Background solid "
        + palette["bottom"]
        + ". "
        + "High-end isometric 3D / clean vector-like educational illustration, nuanced lighting. "
        + "Accent colors "
        + palette["accent"]
        + ". Avoid malformed people or hands; abstract human-free objects preferred."
    )
    payload = {
        "model": cfg.get("OPENAI_IMAGE_MODEL", "gpt-image-2"),
        "prompt": prompt,
        "n": 1,
        "size": "1024x1024",
        "quality": cfg.get("OPENAI_IMAGE_QUALITY", "medium"),
        "output_format": "png",
    }
    result, seconds = call("images/generations", payload, 300)
    data = result["data"][0]
    if not data.get("b64_json"):
        raise ValueError("API không trả ảnh base64; model cần hỗ trợ GPT Image.")
    binary = base64.b64decode(data["b64_json"])
    Path(out).write_bytes(binary)
    return {
        "kind": "illustration",
        "model": payload["model"],
        "request": payload,
        "usage": result.get("usage", {}),
        "seconds": seconds,
        "art_sha256": fingerprint(binary),
        "revised_prompt": data.get("revised_prompt"),
    }


def visual_review(project, png):
    cfg = settings()
    if cfg.get("OPENAI_VISION_QA", "1") != "1":
        return {
            "pass": False,
            "issues": ["Kiểm tra thị giác chưa được bật."],
            "confidence": 0,
            "status": "not_run",
        }
    system = (ROOT / "prompts" / "visual_qa.txt").read_text(encoding="utf-8")
    prompt = json.dumps(
        {
            "central_idea": project["concept"]["idea"],
            "scope": "Illustration only, title not included in this crop.",
        },
        ensure_ascii=False,
    )
    from PIL import Image

    with Image.open(png) as image:
        box = project["render"]["art_bbox"]
        crop = image.crop(
            (max(0, box[0]), max(0, box[1]), min(image.width, box[2]), min(image.height, box[3]))
        )
        buffer = io.BytesIO()
        crop.save(buffer, format="PNG")
        crop_bytes = buffer.getvalue()
    payload = {
        "model": cfg.get("OPENAI_VISION_MODEL", cfg.get("OPENAI_TEXT_MODEL", "gpt-4.1-mini")),
        "messages": [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": "data:image/png;base64," + base64.b64encode(crop_bytes).decode(),
                            "detail": "high",
                        },
                    },
                ],
            },
        ],
        "response_format": {"type": "json_object"},
    }
    result, seconds = call("chat/completions", payload, 120)
    review = json.loads(result["choices"][0]["message"]["content"])
    review["pass"] = review.get("pass") is True and float(review.get("confidence", 0)) >= 0.8
    review["scope"] = "illustration_crop"
    review.update(
        status="completed",
        model=payload["model"],
        usage=result.get("usage", {}),
        seconds=seconds,
        png_sha256=fingerprint(Path(png).read_bytes()),
        request_id=result.get("id"),
    )
    # Store exact prompt, but not the megabyte base64 copy of the public image.
    review["prompt"] = {
        "system": system,
        "user": prompt,
        "full_cover_sha256": review["png_sha256"],
        "image_crop_sha256": fingerprint(crop_bytes),
        "crop_bbox": list(crop.getbbox() or []),
        "crop_coordinates_in_cover": box,
    }
    return review
