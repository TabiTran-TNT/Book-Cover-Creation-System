"""Run in an extracted Git archive, without .env or downloaded source bodies."""

import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app.main import app
from app.render import ROOT


def main():
    assert not (ROOT / ".env").exists(), "Run this verifier in a clean checkout without a key."
    assert not list(
        (ROOT / "data").glob("*-2026.txt")
    ), "Clean checkout should not need private publisher body files."
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        status = client.get("/api/status").json()
        assert status["api_configured"] is False
        sources = client.get("/api/books").json()
        assert len(sources) == 2
        assert all(not s["source_loaded"] for s in sources)
        for slug in ["speaking-june-2026", "writing-may-2026"]:
            response = client.post("/api/demo/" + slug)
            assert response.status_code == 200, response.text
            p = response.json()
            assert p["mode"] == "cached" and p["qa"]["technical_pass"] and p["ocr"]["pass"], p.get(
                "ocr"
            )
            original = p["render"]["layers"]
            edited = client.patch(
                "/api/projects/" + p["id"],
                json={"field": "edition", "value": "07/2026", "expected_revision": 1},
            )
            assert edited.status_code == 200, edited.text
            p2 = edited.json()
            assert p2["revision"] == 2
            assert original["background"] == p2["render"]["layers"]["background"]
            assert original["illustration"] == p2["render"]["layers"]["illustration"]
            assert client.get("/api/projects/" + p["id"] + "/download").status_code == 409
            draft = client.get("/api/projects/" + p["id"] + "/download?draft=true")
            assert draft.status_code == 200 and draft.content.startswith(b"\x89PNG")
    report = {
        "clean_checkout": True,
        "api_key_present": False,
        "downloaded_publisher_body_present": False,
        "cached_books_tested": 2,
        "edit_isolation": True,
        "independent_ocr": True,
        "draft_export": True,
        "paid_api_calls": 0,
        "hidden_dependency_on_original_workspace": False,
    }
    (ROOT / "runtime" / "clean-checkout-result.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report))


if __name__ == "__main__":
    main()
