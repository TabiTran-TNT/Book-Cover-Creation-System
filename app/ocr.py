"""Independent CPU OCR on the rendered typography region, no external service."""

import re, threading, time
from PIL import Image
import numpy as np

_engine = None
_lock = threading.Lock()


def canonical(text):
    table = str.maketrans(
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
    return re.sub(r"\s+", "", text.casefold().translate(table))


def inspect_text(project, png):
    global _engine
    start = time.monotonic()
    top = min(project["render"]["art_bbox"][1], project["render"]["height"])
    with Image.open(png) as im:
        region = im.convert("RGB").crop((0, 0, im.width, max(1, top)))
    with _lock:
        if _engine is None:
            from rapidocr_onnxruntime import RapidOCR

            _engine = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=2)
        results, elapse = _engine(np.array(region))
    lines = [
        {"text": str(r[1]), "confidence": round(float(r[2]), 5), "bbox": r[0]}
        for r in (results or [])
    ]
    observed = " ".join(line["text"] for line in lines)
    stream = canonical(observed)
    matches = {k: canonical(project["book"][k]) in stream for k in ["title", "subtitle", "edition"]}
    confidence = min((r["confidence"] for r in lines), default=0)
    passed = all(matches.values()) and confidence >= 0.85
    return {
        "engine": "RapidOCR ONNX Runtime 1.4.4 CPU",
        "scope": "Typography crop above illustration; English sample covers.",
        "pass": passed,
        "observed_text": observed,
        "matches": matches,
        "minimum_confidence": confidence,
        "threshold": 0.85,
        "lines": lines,
        "seconds": round(time.monotonic() - start, 3),
        "status": "completed",
        "normalization": "Whitespace/case, dash variants, visually identical Latin/Cyrillic glyphs. Original metadata stays unchanged.",
    }
