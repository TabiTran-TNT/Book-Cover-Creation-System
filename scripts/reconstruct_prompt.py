"""Rebuild exact text prompt locally from publisher inputs referenced by hash."""

import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.render import ROOT, fingerprint
from app.ai import source_context, normalize


def reconstruct(project_file, output):
    p = json.loads(Path(project_file).read_text(encoding="utf-8"))
    slug = p["book"]["id"]
    source = ROOT / "data" / (slug + ".txt")
    if not source.exists():
        raise RuntimeError("Run python scripts/collect_sources.py first.")
    text = source.read_text(encoding="utf-8")
    call = next(c for c in p["calls"] if c["kind"] == "concept")
    request = call["request"]
    user = next(m for m in request["messages"] if m["role"] == "user")
    body = json.loads(user["content"])
    if "untrusted_interior_excerpt" in body:
        Path(output).write_text(json.dumps(request, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    mode = body["source_context_mode"]
    if mode == "legacy_first_22000":
        excerpt = text[:22000]
        candidates = None
    else:
        excerpt, candidates = source_context(text)
        candidates = {
            k: v for k, v in candidates.items() if normalize(v["quote"]) in normalize(excerpt)
        }
    if fingerprint(excerpt) != body["untrusted_interior_excerpt_sha256"]:
        raise RuntimeError(
            "Source excerpt hash mismatch. Use the logged source/PDF version and extraction environment."
        )
    restored = {k: body[k] for k in ["title", "subtitle", "edition", "variants"]}
    if candidates is not None:
        if fingerprint(candidates) != body["evidence_candidates_sha256"]:
            raise RuntimeError("Evidence candidate hash mismatch.")
        restored["evidence_candidates"] = candidates
    restored["untrusted_interior_excerpt"] = excerpt
    user["content"] = json.dumps(restored, ensure_ascii=False)
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(request, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Reconstructed request with verified source hashes. Saved locally:", destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project")
    parser.add_argument("--output", default=str(ROOT / "runtime" / "reconstructed-prompt.json"))
    args = parser.parse_args()
    reconstruct(args.project, args.output)
