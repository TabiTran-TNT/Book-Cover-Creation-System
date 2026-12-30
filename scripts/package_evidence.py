"""Create portable replay assets, reproducible source references and measured cost estimates."""

import copy, json, re, shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.render import ROOT, fingerprint
from app import store
from app.ai import settings


def portable(value):
    """Keep exact authored prompts. Reference publisher content by hash rather than reprinting it."""
    if isinstance(value, list):
        return [portable(v) for v in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, v in value.items():
        if key == "text" and "category" in value and isinstance(v, str):
            result["source_text_sha256"] = fingerprint(v)
            result["source_text_characters"] = len(v)
            result["source_text_reference"] = (
                "Fetch sample_url, exclude page 1, use scripts/collect_sources.py to reconstruct locally."
            )
            continue
        if key == "content" and value.get("role") == "user" and isinstance(v, str):
            try:
                body = json.loads(v)
                if "untrusted_interior_excerpt" in body:
                    text = body.pop("untrusted_interior_excerpt")
                    body["untrusted_interior_excerpt_sha256"] = fingerprint(text)
                    body["untrusted_interior_excerpt_reference"] = (
                        "Reconstruct using app.ai.source_context; legacy calls used first 22000 characters including page 2. See source_context_mode."
                    )
                    body["source_context_mode"] = (
                        "chapters_from_page_4"
                        if "evidence_candidates" in body
                        else "legacy_first_22000"
                    )
                    if "evidence_candidates" in body:
                        body["evidence_candidates_sha256"] = fingerprint(
                            body.pop("evidence_candidates")
                        )
                        body["evidence_candidates_reference"] = (
                            "Reconstruct with app.ai.source_context from the original PDF interior."
                        )
                    result[key] = json.dumps(body, ensure_ascii=False)
                    continue
            except (ValueError, TypeError):
                pass
        result[key] = portable(v)
    return result


def estimate(call):
    u = call.get("usage", {})
    if call.get("kind") == "illustration":
        text = u.get("input_tokens_details", {}).get("text_tokens", u.get("input_tokens", 0))
        image = u.get("input_tokens_details", {}).get("image_tokens", 0)
        output = u.get("output_tokens_details", {}).get("image_tokens", u.get("output_tokens", 0))
        return (text * 5 + image * 8 + output * 30) / 1_000_000
    cached = u.get("prompt_tokens_details", {}).get("cached_tokens", 0)
    return (
        (u.get("prompt_tokens", 0) - cached) * 0.4
        + cached * 0.1
        + u.get("completion_tokens", 0) * 1.6
    ) / 1_000_000


def main():
    evidence = ROOT / "evidence"
    selections = [
        ("01-speaking-before", "speaking-june-2026"),
        ("04-writing-second-book", "writing-may-2026"),
    ]
    for folder, slug in selections:
        source = evidence / folder / "project.json"
        if not source.exists():
            raise RuntimeError("Missing " + str(source))
        p = json.loads(source.read_text(encoding="utf-8"))
        cached = evidence / "cached" / slug
        cached.mkdir(parents=True, exist_ok=True)
        cp = portable(p)
        cp["cached_source_excerpt"] = "\n".join(
            f'[Trang {e["page"]}] {e["quote"]}' for e in p["concept"].get("evidence", [])
        )
        cp["cached_notice"] = "Replay of an actual logged AI run. No new inference is claimed."
        (cached / "project.json").write_text(
            json.dumps(cp, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (cached / "illustration.png").write_bytes(
            (store.RUNTIME / "projects" / p["id"] / "illustration.png").read_bytes()
        )
    # Deduplicate per provider request ID; legacy image calls identified by art hash.
    calls = {}
    for path in (store.RUNTIME / "projects").glob("*/revision-*.json"):
        p = json.loads(path.read_text(encoding="utf-8"))
        allcalls = list(p.get("calls", []))
        vision = p.get("vision", {})
        if vision.get("usage"):
            allcalls.append({"kind": "visual_review", **vision})
        for c in allcalls:
            key = (
                c.get("request_id")
                or c.get("art_sha256")
                or fingerprint(
                    {"kind": c.get("kind"), "usage": c.get("usage"), "prompt": c.get("prompt")}
                )
            )
            calls[key] = {
                "kind": c.get("kind"),
                "model": c.get("model"),
                "usage": c.get("usage", {}),
                "seconds": c.get("seconds"),
                "request_id": c.get("request_id"),
                "source_project": p["id"],
                "estimated_usd": round(estimate(c), 6),
            }
    # Early legacy reviews were overwritten by same-revision recheck; archived evidence preserves some.
    for f in evidence.rglob("project.json"):
        if "cached" in f.parts:
            continue
        p = json.loads(f.read_text(encoding="utf-8"))
        v = p.get("vision", {})
        if v.get("usage"):
            key = v.get("request_id") or fingerprint(
                {"kind": "visual_review", "usage": v.get("usage"), "prompt": v.get("prompt")}
            )
            calls.setdefault(
                key,
                {
                    "kind": "visual_review",
                    "model": v.get("model"),
                    "usage": v.get("usage"),
                    "seconds": v.get("seconds"),
                    "estimated_usd": round(estimate(v), 6),
                    "source_project": p["id"],
                },
            )
    allcalls = list(calls.values())
    images = sum(c["kind"] == "illustration" for c in allcalls)
    total = sum(c["estimated_usd"] for c in allcalls)
    costs = {
        "currency": "USD",
        "type": "Usage-based estimate, NOT an invoice or verified billed spend",
        "rate_assumptions_per_million": {
            "gpt-4.1-mini_input": 0.4,
            "gpt-4.1-mini_cached_input": 0.1,
            "gpt-4.1-mini_output": 1.6,
            "gpt-image-2_text_input": 5,
            "gpt-image-2_image_input": 8,
            "gpt-image-2_image_output": 30,
        },
        "pricing_sources": [
            "https://developers.openai.com/api/docs/pricing?image-pricing-expanded=true&latest-pricing-expanded=true",
            "https://developers.openai.com/api/docs/models/gpt-4.1-mini",
        ],
        "pricing_note": "Conservative Standard image-token assumptions; provider pricing UI distinguishes Standard/Batch. Verify actual billing in dashboard. No taxes, exchange rate, hosting or Codex subscription included.",
        "logged_calls": len(allcalls),
        "generated_illustrations": images,
        "estimated_total_logged_usd": round(total, 6),
        "estimated_per_generated_illustration_including_logged_analysis_and_review_usd": (
            round(total / images, 6) if images else None
        ),
        "estimated_per_two_selected_books_including_rejected_trial_usd": round(total / 2, 6),
        "coverage_note": "Early legacy reviews without persistent request log may be missing. These figures summarize preserved API usage, not all possible billed requests.",
        "calls": allcalls,
    }
    (evidence / "costs.json").write_text(
        json.dumps(costs, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    # Remove publisher body text from distributable logs; local runtime keeps full originals.
    count = 0
    for path in evidence.rglob("*.json"):
        obj = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(portable(obj), ensure_ascii=False, indent=2), encoding="utf-8")
        count += 1
    # Verify exact local secret is absent without ever printing it.
    secret = settings().get("OPENAI_API_KEY", "")
    bad = []
    for folder in ["app", "static", "prompts", "evidence", "docs", "data"]:
        for f in (ROOT / folder).rglob("*"):
            if not f.is_file() or f.suffix.lower() not in {
                ".json",
                ".txt",
                ".md",
                ".py",
                ".js",
                ".html",
                ".svg",
                ".css",
            }:
                continue
            if f.parent == ROOT / "data" and f.suffix == ".txt":
                continue
            data = f.read_text(encoding="utf-8", errors="ignore")
            if secret and secret in data:
                bad.append(str(f.relative_to(ROOT)))
            if re.search(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{25,}", data):
                bad.append(str(f.relative_to(ROOT)))
    if bad:
        raise RuntimeError("Secret scan failed in: " + ", ".join(bad))
    proof = {}
    for name in [
        "01-speaking-before",
        "02-speaking-after-detail",
        "03-speaking-after-brand",
        "04-writing-second-book",
    ]:
        p = json.loads((evidence / name / "project.json").read_text(encoding="utf-8"))
        proof[name] = {
            "id": p["id"],
            "revision": p["revision"],
            "layers": p["render"]["layers"],
            "png_sha256": p["render"]["png_sha256"],
            "release_allowed": p["qa"]["release_allowed"],
        }
    proof["edit_isolation"] = {
        k: proof["01-speaking-before"]["layers"][k]
        == proof["02-speaking-after-detail"]["layers"][k]
        for k in ["background", "illustration", "typography"]
    }
    proof["brand_isolation"] = {
        k: proof["02-speaking-after-detail"]["layers"][k]
        == proof["03-speaking-after-brand"]["layers"][k]
        for k in ["background", "illustration", "typography"]
    }
    (evidence / "verification.json").write_text(
        json.dumps(proof, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        "Packaged",
        count,
        "JSON evidence files. Secret scan passed. Estimated logged USD:",
        round(total, 4),
    )


if __name__ == "__main__":
    main()
