import copy, json, tempfile, unittest
from unittest.mock import patch
from pathlib import Path
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient
from app.main import app, finalize, art_path
from app import store
from app.render import read_brand, render, check_quality, contrast
from app.ai import source_context, optical_normalize


def fixture():
    return {
        "id": "test-project",
        "revision": 1,
        "layout": {},
        "book": {
            "title": "IELTS",
            "subtitle": "Speaking Tests\nAnalysis",
            "edition": "06–2026",
            "category": "speaking",
            "text": "Source interior excerpt. Simple answer. Upgraded Answer. " * 5,
            "excluded_pages": [1],
            "url": "https://zim.vn/sach",
        },
        "concept": {
            "name": "A bridge",
            "idea": "Ideas become fluent speech",
            "evidence_verified": True,
        },
        "mode": "test",
    }


class RendererTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.art = self.root / "art.png"
        im = Image.new("RGB", (1024, 1024), "#66260F")
        d = ImageDraw.Draw(im)
        d.ellipse((150, 150, 870, 870), fill="#EDC48B")
        im.save(self.art)
        self.brand = read_brand()

    def tearDown(self):
        self.temp.cleanup()

    def draw(self, p, b=None):
        return render(p, self.art, self.root / "cover.png", b or self.brand)

    def test_valid_baseline_and_real_png_dimensions(self):
        p = fixture()
        m = self.draw(p)
        q = check_quality(p, m, self.brand)
        self.assertTrue(q["technical_pass"], q)
        self.assertFalse(q["release_allowed"], "Technical checks alone must never allow release")
        with Image.open(self.root / "cover.png") as im:
            self.assertEqual(im.size, (1240, 1754))

    def test_edit_isolation_hashes_and_pixels_outside_text(self):
        p = fixture()
        a = self.draw(p)
        before = Image.open(self.root / "cover.png").copy()
        p["book"]["edition"] = "07–2026"
        b = self.draw(p)
        after = Image.open(self.root / "cover.png")
        self.assertEqual(a["layers"]["background"], b["layers"]["background"])
        self.assertEqual(a["layers"]["illustration"], b["layers"]["illustration"])
        self.assertNotEqual(a["layers"]["typography"], b["layers"]["typography"])
        self.assertEqual(
            before.crop((0, 820, 1240, 1754)).tobytes(), after.crop((0, 820, 1240, 1754)).tobytes()
        )

    def test_brand_recolor_keeps_exact_illustration(self):
        p = fixture()
        a = self.draw(p)
        changed = copy.deepcopy(self.brand)
        changed["palettes"]["speaking"]["top"] = "#884018"
        changed["version"] += 1
        b = self.draw(p, changed)
        self.assertNotEqual(a["layers"]["background"], b["layers"]["background"])
        self.assertEqual(a["layers"]["illustration"], b["layers"]["illustration"])
        self.assertEqual(a["layers"]["typography"], b["layers"]["typography"])

    def test_low_contrast_is_blocked(self):
        p = fixture()
        p["text_color"] = "#9C4520"
        q = check_quality(p, self.draw(p), self.brand)
        self.assertFalse(next(c for c in q["checks"] if c["code"] == "contrast")["passed"])

    def test_single_unbreakable_title_overflows_and_is_blocked(self):
        p = fixture()
        p["book"]["title"] = "UNBREAKABLETITLE" * 6
        q = check_quality(p, self.draw(p), self.brand)
        self.assertFalse(next(c for c in q["checks"] if c["code"] == "safe_area")["passed"])

    def test_art_overlap_is_blocked(self):
        p = fixture()
        p["layout"]["art_y"] = 640
        q = check_quality(p, self.draw(p), self.brand)
        self.assertFalse(next(c for c in q["checks"] if c["code"] == "art_text")["passed"])

    def test_missing_edition_is_blocked(self):
        p = fixture()
        p["book"]["edition"] = ""
        q = check_quality(p, self.draw(p), self.brand)
        self.assertFalse(next(c for c in q["checks"] if c["code"] == "required_text")["passed"])

    def test_no_cover_exclusion_is_blocked(self):
        p = fixture()
        p["book"]["excluded_pages"] = []
        q = check_quality(p, self.draw(p), self.brand)
        self.assertFalse(next(c for c in q["checks"] if c["code"] == "source")["passed"])

    def test_contrast_known_values(self):
        self.assertAlmostEqual(contrast("#FFFFFF", "#000000"), 21)
        self.assertAlmostEqual(contrast("#FFFFFF", "#FFFFFF"), 1)

    def test_sources_skip_publisher_and_return_exact_short_quotes(self):
        source = "[Trang 2]\nPublisher mission and common boilerplate for every title\n[Trang 4]\nSimple answers become richer through structured practice\nA second exact source sentence with enough words\n"
        excerpt, candidates = source_context(source)
        self.assertNotIn("Publisher mission", excerpt)
        self.assertGreaterEqual(len(candidates), 2)
        self.assertTrue(
            all(
                v["quote"] in source and len(v["quote"].split()) <= 12 and v["page"] == 4
                for v in candidates.values()
            )
        )

    def test_optical_comparison_preserves_real_typos(self):
        self.assertEqual(optical_normalize("05–2026"), optical_normalize("05-2026"))
        self.assertEqual(optical_normalize("Analyѕis"), optical_normalize("Analysis"))
        self.assertNotEqual(optical_normalize("Analsis"), optical_normalize("Analysis"))

    def test_cpu_ocr_reads_pixels_and_rejects_wrong_expected_edition(self):
        from app.ocr import inspect_text

        p = fixture()
        p["render"] = self.draw(p)
        actual = inspect_text(p, self.root / "cover.png")
        self.assertTrue(actual["pass"], actual)
        p["book"]["edition"] = "12/2099"
        wrong = inspect_text(p, self.root / "cover.png")
        self.assertFalse(wrong["pass"])
        self.assertFalse(wrong["matches"]["edition"])


class APITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = store.DB
        self.old_runtime = store.RUNTIME
        store.RUNTIME = Path(self.tmp.name)
        store.DB = store.RUNTIME / "test.sqlite3"
        self.client = TestClient(app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        store.DB = self.old
        store.RUNTIME = self.old_runtime
        self.tmp.cleanup()

    def test_home_sources_and_secret_never_exposed(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        status = self.client.get("/api/status").json()
        self.assertNotIn("OPENAI_API_KEY", str(status))
        self.assertIsInstance(status["api_configured"], bool)
        books = self.client.get("/api/books").json()
        self.assertGreaterEqual(len(books), 2)
        for b in books:
            self.assertIn(1, b["excluded_pages"])

    def test_unknown_project_returns_404(self):
        self.assertEqual(self.client.get("/api/projects/doesnotexist").status_code, 404)

    def test_invalid_brand_font_path_is_rejected(self):
        self.assertEqual(
            self.client.put("/api/brand", json={"font_regular": "../secret.ttf"}).status_code, 400
        )

    def test_malformed_pdf_returns_clear_400(self):
        self.assertEqual(self.client.post("/api/source/pdf", content=b"not a pdf").status_code, 400)

    def test_idempotent_job_creation(self):
        # Direct store check avoids billable worker execution.
        a = store.job_create({"book": {}}, "same-id")
        b = store.job_create({"book": {}}, "same-id")
        self.assertEqual(a["id"], b["id"])
        store.job_update(a["id"], state="completed")

    def make_project(self):
        p = fixture()
        art_path(p).parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (1024, 1024), "#66260F").save(art_path(p))
        finalize(p)
        store.save_project(p)
        return p

    def test_revision_conflict_prevents_lost_edit(self):
        p = self.make_project()
        a = self.client.patch(
            "/api/projects/" + p["id"],
            json={"field": "edition", "value": "07/2026", "expected_revision": 1},
        )
        self.assertEqual(a.status_code, 200)
        self.assertEqual(a.json()["revision"], 2)
        stale = self.client.patch(
            "/api/projects/" + p["id"],
            json={"field": "edition", "value": "08/2026", "expected_revision": 1},
        )
        self.assertEqual(stale.status_code, 409)

    def test_global_brand_change_does_not_change_unrelated_edit_layers(self):
        p = self.make_project()
        new = copy.deepcopy(read_brand())
        new["palettes"]["speaking"]["top"] = "#123456"
        new["version"] += 1
        with patch("app.main.read_brand", return_value=new):
            r = self.client.patch(
                "/api/projects/" + p["id"],
                json={"field": "edition", "value": "07/2026", "expected_revision": 1},
            )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(
            p["render"]["layers"]["background"], r.json()["render"]["layers"]["background"]
        )
        self.assertEqual(
            p["render"]["layers"]["illustration"], r.json()["render"]["layers"]["illustration"]
        )

    def test_publish_export_is_blocked_without_review_but_draft_is_available(self):
        p = self.make_project()
        self.assertEqual(self.client.get("/api/projects/" + p["id"] + "/download").status_code, 409)
        draft = self.client.get("/api/projects/" + p["id"] + "/download?draft=true")
        self.assertEqual(draft.status_code, 200)
        self.assertTrue(draft.content.startswith(b"\x89PNG"))


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = store.DB
        store.DB = Path(self.tmp.name) / "state.db"
        store.initialize()

    def tearDown(self):
        store.DB = self.old
        self.tmp.cleanup()

    def test_restart_preserves_queued_and_fails_interrupted_job(self):
        running = store.job_create({}, "running")
        queued = store.job_create({}, "queued")
        store.job_update(running["id"], state="running")
        store.initialize()
        self.assertEqual(store.job_get(running["id"])["state"], "failed")
        self.assertEqual(store.job_get(queued["id"])["state"], "queued")

    def test_queue_is_bounded(self):
        for i in range(8):
            store.job_create({}, str(i))
        with self.assertRaises(ValueError):
            store.job_create({}, "overflow")


if __name__ == "__main__":
    unittest.main()
