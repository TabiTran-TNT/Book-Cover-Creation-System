import base64, copy, io, json, os, threading, time, uuid, zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pypdf import PdfReader
from . import store, ai
from .render import ROOT, read_brand, render, check_quality, fingerprint

stop = threading.Event()
mutation_lock = threading.RLock()


def project_dir(pid):
    return store.RUNTIME / "projects" / pid


def png_path(p):
    return project_dir(p["id"]) / f'cover-{p["revision"]:03d}.png'


def art_path(p):
    return project_dir(p["id"]) / "illustration.png"


def finalize(p, run_vision=False):
    brand = p.get("brand_snapshot") or read_brand()
    p.setdefault("brand_snapshot", brand)
    metadata = render(p, art_path(p), png_path(p), brand)
    p["render"] = metadata
    p["qa"] = check_quality(p, metadata, brand)
    try:
        from .ocr import inspect_text

        p["ocr"] = inspect_text(p, png_path(p))
    except Exception as e:
        p["ocr"] = {
            "pass": False,
            "status": "error",
            "observed_text": "",
            "issues": [ai.safe_error(e)],
        }
    if run_vision:
        try:
            p["vision"] = ai.visual_review(p, png_path(p))
            if p["vision"].get("status") == "completed":
                p.setdefault("calls", []).append(
                    {
                        "kind": "visual_review",
                        **{
                            k: p["vision"].get(k)
                            for k in ["model", "usage", "seconds", "request_id", "prompt"]
                        },
                    }
                )
        except Exception as e:
            p["vision"] = {"pass": False, "status": "error", "issues": [ai.safe_error(e)]}
    else:
        p["vision"] = {
            "pass": False,
            "status": "not_run",
            "issues": ["Bản này chưa được kiểm tra thị giác."],
        }
    evidence = p["concept"].get("evidence_verified", False)
    p["qa"]["evidence_verified"] = evidence
    p["qa"]["policy_version"] = 2
    p["qa"]["ocr_pass"] = p["ocr"].get("pass", False)
    p["qa"]["release_allowed"] = (
        p["qa"]["technical_pass"]
        and p["vision"].get("pass", False)
        and p["qa"]["ocr_pass"]
        and evidence
    )
    p["qa"]["reason"] = (
        "Đạt kiểm tra đã triển khai; xem giới hạn trong báo cáo QA."
        if p["qa"]["release_allowed"]
        else "Chưa đủ điều kiện xuất bản: xem từng kiểm tra bên dưới."
    )
    return p


def worker():
    while not stop.is_set():
        job = store.next_job()
        if not job:
            stop.wait(0.6)
            continue
        jid = job["id"]
        try:
            store.job_update(jid, state="running", step="Đọc nội dung và tìm ý tưởng")
            body = job["payload"]
            book = body["book"]
            count = body.get("variants", 1)
            brand = read_brand()
            plan, analysislog = ai.analyze(book, count)
            joblogs = store.RUNTIME / "job-logs"
            joblogs.mkdir(exist_ok=True)
            (joblogs / (jid + ".json")).write_text(
                json.dumps({"plan": plan, "call": analysislog}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            if any(not c.get("evidence_verified") for c in plan["concepts"][:count]):
                raise ValueError(
                    "Ý tưởng bị chặn vì không có đủ hai dẫn chứng đúng trang. Chưa gọi model ảnh; thử lại với nội dung chương sách rõ hơn."
                )
            results = []
            for index, concept in enumerate(plan["concepts"][:count]):
                store.job_update(jid, step=f"Vẽ minh họa {index+1}/{count}")
                pid = uuid.uuid4().hex[:16]
                directory = project_dir(pid)
                directory.mkdir(parents=True)
                p = {
                    "id": pid,
                    "revision": 1,
                    "renderer_version": 2,
                    "brand_snapshot": brand,
                    "book": book,
                    "concept": concept,
                    "summary": plan["summary"],
                    "created": time.time(),
                    "mode": "live",
                    "layout": {},
                    "calls": [analysislog],
                    "job_id": jid,
                }
                (directory / "concept-prompt.json").write_text(
                    json.dumps(analysislog, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                imagelog = ai.generate_art(concept, brand, book["category"], art_path(p))
                p["calls"].append(imagelog)
                store.job_update(jid, step=f"Dựng chữ và kiểm tra {index+1}/{count}")
                finalize(p, run_vision=True)
                with mutation_lock:
                    store.save_project(
                        p, "generated", {"job_id": jid, "source_sha256": fingerprint(book["text"])}
                    )
                results.append(pid)
                # Persist partial success if a later variant fails.
                store.job_update(jid, result={"projects": results})
            store.job_update(jid, state="completed", step="Hoàn tất", result={"projects": results})
        except Exception as e:
            store.job_update(jid, state="failed", step="Cần xử lý", error=ai.safe_error(e))


@asynccontextmanager
async def lifespan(app):
    store.initialize()
    stop.clear()
    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    yield
    stop.set()
    thread.join(timeout=2)


app = FastAPI(title="ZIM Cover Studio", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
app.mount("/assets", StaticFiles(directory=ROOT / "assets"), name="assets")


@app.get("/")
def home():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/status")
def status():
    cfg = ai.settings()
    return {
        "api_configured": ai.configured(),
        "text_model": cfg.get("OPENAI_TEXT_MODEL", "gpt-4.1-mini"),
        "image_model": cfg.get("OPENAI_IMAGE_MODEL", "gpt-image-2"),
        "vision_qa": cfg.get("OPENAI_VISION_QA", "1") == "1",
        "queue_limit": 8,
    }


def hydrate_book(path):
    b = json.loads(path.read_text(encoding="utf-8"))
    textfile = path.with_suffix(".txt")
    b["text"] = textfile.read_text(encoding="utf-8") if textfile.exists() else ""
    b["source_loaded"] = bool(b["text"])
    return b


@app.get("/api/books")
def books():
    return [hydrate_book(f) for f in (ROOT / "data").glob("*-2026.json")]


@app.post("/api/source/book/{bid}")
def load_book(bid: str):
    allowed = {f.stem: f for f in (ROOT / "data").glob("*-2026.json")}
    if bid not in allowed:
        raise HTTPException(404, "Không tìm thấy nguồn sách.")
    b = hydrate_book(allowed[bid])
    if b["source_loaded"]:
        return b
    import requests

    try:
        r = requests.get(b["sample_url"], timeout=60)
        r.raise_for_status()
        if len(r.content) > 12 * 1024 * 1024:
            raise ValueError("PDF nguồn vượt quá 12 MB.")
        reader = PdfReader(io.BytesIO(r.content))
        b["text"] = "\n\n".join(
            f'[Trang {i+1}]\n{p.extract_text() or ""}' for i, p in enumerate(reader.pages) if i >= 1
        )
        allowed[bid].with_suffix(".txt").write_text(b["text"], encoding="utf-8")
        b["source_loaded"] = True
        return b
    except Exception as e:
        raise HTTPException(
            502, "Không tải được bản đọc thử. Bạn có thể tải PDF trực tiếp. " + ai.safe_error(e)
        )


@app.get("/api/references")
def refs():
    return json.loads((ROOT / "data" / "references.json").read_text(encoding="utf-8"))


@app.get("/api/brand")
def brand():
    return read_brand()


@app.put("/api/brand")
def update_brand(body: dict):
    with mutation_lock:
        old = read_brand()
        new = copy.deepcopy(old)
        for k in ["wordmark", "text_color", "palettes", "font_regular", "font_bold", "logo_asset"]:
            if k in body:
                new[k] = body[k]
        try:
            from PIL import ImageColor

            ImageColor.getrgb(new["text_color"])
            for pal in new["palettes"].values():
                for color in ["top", "bottom", "accent"]:
                    ImageColor.getrgb(pal[color])
            for k in ["font_regular", "font_bold"]:
                if (
                    Path(new[k]).name != new[k]
                    or not (ROOT / "assets" / "fonts" / new[k]).is_file()
                ):
                    raise ValueError("Font chưa được tải lên.")
            if new.get("logo_asset") and (
                Path(new["logo_asset"]).name != new["logo_asset"]
                or not (ROOT / "assets" / new["logo_asset"]).is_file()
            ):
                raise ValueError("Logo không hợp lệ.")
            if not str(new["wordmark"]).strip() or len(new["wordmark"]) > 60:
                raise ValueError("Tên thương hiệu phải từ 1 đến 60 ký tự.")
        except Exception as e:
            raise HTTPException(400, str(e))
        new["version"] = old["version"] + 1
        target = ROOT / "brand" / "brand.json"
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(new, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, target)
        # Applied on next render; existing covers remain immutable revision artifacts.
        return new


@app.post("/api/brand/assets/{kind}")
async def upload_brand_asset(kind: str, request: Request):
    data = await request.body()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(413, "Tối đa 5 MB.")
    if kind == "logo":
        try:
            im = Image.open(io.BytesIO(data))
            im.verify()
            image = Image.open(io.BytesIO(data)).convert("RGBA")
        except Exception:
            raise HTTPException(400, "Logo cần là ảnh PNG/JPEG hợp lệ.")
        name = "brand-logo-" + fingerprint(data)[:12] + ".png"
        image.save(ROOT / "assets" / name)
    elif kind == "font":
        from PIL import ImageFont

        try:
            ImageFont.truetype(io.BytesIO(data), 24)
        except Exception:
            raise HTTPException(400, "Font TTF/OTF không hợp lệ.")
        name = "custom-" + fingerprint(data)[:12] + ".ttf"
        (ROOT / "assets" / "fonts" / name).write_bytes(data)
    else:
        raise HTTPException(400, "Loại asset không hợp lệ.")
    return {"asset": name}


@app.post("/api/source/pdf")
async def extract_pdf(request: Request):
    data = await request.body()
    if len(data) > 12 * 1024 * 1024:
        raise HTTPException(413, "PDF tối đa 12 MB.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if len(reader.pages) > 100:
            raise ValueError("Bản đọc thử tối đa 100 trang.")
        pages = [
            f'[Trang {i+1}]\n{p.extract_text() or ""}' for i, p in enumerate(reader.pages) if i >= 1
        ]
        text = "\n\n".join(pages)[:100000]
        if len(text.strip()) < 120:
            raise ValueError(
                "PDF không có đủ text. Dùng bản có text hoặc dán nội dung đã OCR, không có bìa."
            )
        return {
            "text": text,
            "source_pages": len(reader.pages),
            "excluded_pages": [1],
            "source_sha256": fingerprint(data),
        }
    except Exception as e:
        raise HTTPException(400, ai.safe_error(e))


@app.post("/api/jobs")
def start_job(body: dict):
    if not ai.configured():
        raise HTTPException(400, "Chưa có API key. Thiết lập OPENAI_API_KEY trong .env.")
    book = body.get("book", {})
    if any(
        not isinstance(book.get(k), str) or not book[k].strip()
        for k in ["title", "subtitle", "edition", "text", "category"]
    ):
        raise HTTPException(400, "Điền đủ thông tin và nội dung sách.")
    if len(book["text"]) < 120 or len(book["text"]) > 100000:
        raise HTTPException(400, "Nội dung phải dài từ 120 đến 100.000 ký tự.")
    if book["category"] not in read_brand()["palettes"]:
        raise HTTPException(400, "Dòng sách chưa có bảng màu.")
    if 1 not in book.get("excluded_pages", []):
        raise HTTPException(400, "Cần xác nhận đã loại trang bìa.")
    count = body.get("variants", 1)
    if type(count) != int or not 1 <= count <= 3:
        raise HTTPException(400, "Chọn từ 1 đến 3 phương án.")
    try:
        return store.job_create(
            {"book": book, "variants": count}, body.get("request_key") or uuid.uuid4().hex
        )
    except ValueError as e:
        raise HTTPException(429, str(e))


@app.get("/api/jobs/{jid}")
def get_job(jid: str):
    job = store.job_get(jid)
    if not job:
        raise HTTPException(404, "Không tìm thấy tác vụ.")
    job.pop("payload", None)
    return job


def current_policy(p):
    if p.get("qa", {}).get("policy_version", 1) < 2:
        p["qa"]["release_allowed"] = False
        p["qa"]["reason"] = "Phiên bản cũ cần kiểm tra lại theo cổng OCR độc lập mới."
    return p


@app.get("/api/projects")
def projects():
    return [current_policy(p) for p in store.projects_list()]


def get_project(pid):
    p = store.project_get(pid)
    if not p:
        raise HTTPException(404, "Không tìm thấy bìa.")
    return current_policy(p)


@app.get("/api/projects/{pid}")
def project(pid: str):
    return get_project(pid)


@app.get("/api/projects/{pid}/image")
def image(pid: str, revision: int | None = None):
    p = get_project(pid)
    rev = revision or p["revision"]
    if rev < 1 or rev > p["revision"]:
        raise HTTPException(404, "Phiên bản không tồn tại.")
    path = project_dir(pid) / f"cover-{rev:03d}.png"
    if not path.is_file():
        raise HTTPException(404, "Ảnh không tồn tại.")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-cache"})


@app.patch("/api/projects/{pid}")
def edit(pid: str, body: dict):
    with mutation_lock:
        original = get_project(pid)
        p = copy.deepcopy(original)
        expected = body.get("expected_revision")
        if expected is not None and expected != p["revision"]:
            raise HTTPException(409, "Bìa đã được cập nhật ở cửa sổ khác. Tải lại trước khi sửa.")
        field = body.get("field")
        value = body.get("value")
        if field in ["title", "subtitle", "edition"]:
            if not isinstance(value, str) or not value.strip() or len(value) > 250:
                raise HTTPException(400, "Nội dung cần từ 1 đến 250 ký tự.")
            p["book"][field] = value
        elif field == "layout":
            if not isinstance(value, dict):
                raise HTTPException(400, "Bố cục không hợp lệ.")
            allowed = {
                "text_x": (112, 300),
                "title_y": (230, 460),
                "art_y": (700, 1050),
                "art_x": (-100, 100),
                "art_width": (850, 1240),
                "art_height": (650, 950),
            }
            for k, v in value.items():
                if (
                    k not in allowed
                    or type(v) not in (int, float)
                    or not allowed[k][0] <= v <= allowed[k][1]
                ):
                    raise HTTPException(400, "Vị trí nằm ngoài giới hạn nhận diện.")
            p["layout"].update(value)
        elif field == "apply_brand":
            p["brand_snapshot"] = read_brand()
        else:
            raise HTTPException(400, "Chi tiết chưa được hỗ trợ.")
        p["revision"] += 1
        finalize(p)
        p["change"] = {
            "field": field,
            "before_layers": original["render"]["layers"],
            "after_layers": p["render"]["layers"],
            "unchanged_layers": [
                k
                for k, v in original["render"]["layers"].items()
                if p["render"]["layers"].get(k) == v
            ],
        }
        return store.save_project(p, "edit", p["change"])


@app.post("/api/projects/{pid}/qa")
def review(pid: str):
    with mutation_lock:
        p = get_project(pid)
        finalize(p, run_vision=True)
        return store.save_project(p, "quality_check", p["qa"])


@app.get("/api/projects/{pid}/download")
def download(pid: str, draft: bool = False):
    p = get_project(pid)
    if not draft and not p["qa"]["release_allowed"]:
        raise HTTPException(
            409, "Bản này chưa đạt cổng kiểm tra xuất bản. Có thể tải bản nháp để xem."
        )
    if not draft and fingerprint(png_path(p).read_bytes()) != p["render"]["png_sha256"]:
        raise HTTPException(409, "PNG không khớp phiên bản đã kiểm tra. Chạy kiểm tra lại.")
    prefix = "draft" if draft else "cover"
    return FileResponse(
        png_path(p), media_type="image/png", filename=f'{prefix}-{pid}-v{p["revision"]}.png'
    )


@app.get("/api/projects/{pid}/audit")
def audit(pid: str):
    p = get_project(pid)
    return {"project": p, "events": store.events(pid)}


@app.get("/api/projects/{pid}/bundle")
def bundle(pid: str):
    p = get_project(pid)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for f in project_dir(pid).glob("*"):
            if f.is_file():
                z.write(f, f.name)
        z.writestr(
            "audit.json",
            json.dumps({"project": p, "events": store.events(pid)}, ensure_ascii=False, indent=2),
        )
    return Response(
        buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="audit-{pid}.zip"'},
    )


@app.post("/api/demo/{sample}")
def demo(sample: str):
    # Replays an explicitly named cached AI run; never impersonates live generation.
    source = ROOT / "evidence" / "cached" / sample
    if not source.is_dir() or sample not in ["speaking-june-2026", "writing-may-2026"]:
        raise HTTPException(404, "Chưa có kết quả lưu sẵn cho sách này. Dùng Tạo bằng AI.")
    p = json.loads((source / "project.json").read_text(encoding="utf-8"))
    p["id"] = uuid.uuid4().hex[:16]
    p["revision"] = 1
    p["mode"] = "cached"
    p["layout"] = {}
    p["created"] = time.time()
    # Restore local source if downloaded; cached playback can operate without it.
    local = ROOT / "data" / (sample + ".txt")
    p["book"]["text"] = (
        local.read_text(encoding="utf-8")
        if local.exists()
        else p.get("cached_source_excerpt", "Nội dung đã được phân tích ở lần chạy có log lưu kèm.")
    )
    out = project_dir(p["id"])
    out.mkdir(parents=True)
    (out / "illustration.png").write_bytes((source / "illustration.png").read_bytes())
    finalize(p)
    return store.save_project(
        p,
        "cached_replay",
        {"source": sample, "notice": "Phát lại kết quả AI đã lưu, không gọi model."},
    )
