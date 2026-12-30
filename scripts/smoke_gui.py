"""Browser smoke test; uses cached AI assets and makes NO billable AI requests."""

import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence"


def main():
    with sync_playwright() as pw:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(
            **({"executable_path": str(chrome)} if chrome.exists() else {}), headless=True
        )
        context = browser.new_context(viewport={"width": 1600, "height": 1050})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("http://127.0.0.1:8765")
        page.wait_for_function("state.books.length===2")
        page.locator("#sample-select").select_option("speaking-june-2026")
        page.locator("#cached-demo").click()
        page.wait_for_function('state.project?.mode==="cached"')
        before = page.evaluate("state.project.render.layers")
        page.locator("#edit-field").select_option("edition")
        page.locator("#edit-value").fill("06 / 2026")
        page.locator("#save-edit").click()
        page.wait_for_function("state.project.revision===2")
        after = page.evaluate("state.project.render.layers")
        assert (
            before["background"] == after["background"]
            and before["illustration"] == after["illustration"]
        )
        assert before["typography"] != after["typography"]
        page.locator('[data-editor="quality"]').click()
        page.wait_for_timeout(500)
        assert page.locator("#release-download").is_disabled()
        page.screenshot(path=str(OUT / "cached-edit-qa-gui.png"), full_page=True)
        page.locator('[data-page="library"]').click()
        page.wait_for_function('document.querySelectorAll(".library-card").length>0')
        page.screenshot(path=str(OUT / "library-gui.png"), full_page=True)
        page.locator('[data-page="brand"]').click()
        assert page.locator("#brand-wordmark").is_visible()
        page.locator('[data-page="studio"]').click()
        selected = json.loads(
            (OUT / "03-speaking-after-brand" / "project.json").read_text(encoding="utf-8")
        )
        page.evaluate('async pid=>showProject(await api("/projects/"+pid))', selected["id"])
        page.locator('[data-editor="details"]').click()
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(700)
        page.screenshot(path=str(OUT / "studio-final.png"), full_page=True)
        mobile = browser.new_context(
            viewport={"width": 390, "height": 844}, is_mobile=True, device_scale_factor=1
        )
        mp = mobile.new_page()
        mp.on("pageerror", lambda e: errors.append(str(e)))
        mp.goto("http://127.0.0.1:8765")
        mp.wait_for_function("state.books.length===2")
        mp.wait_for_timeout(500)
        overflow = mp.evaluate("document.documentElement.scrollWidth>window.innerWidth")
        assert not overflow, "Mobile page has horizontal overflow"
        mp.screenshot(path=str(OUT / "mobile-gui.png"), full_page=True)
        mobile.close()
        diagram = browser.new_page(viewport={"width": 1440, "height": 850})
        diagram.set_content((ROOT / "docs" / "ARCHITECTURE.svg").read_text(encoding="utf-8"))
        diagram.evaluate("document.fonts.ready")
        diagram.screenshot(path=str(ROOT / "docs" / "ARCHITECTURE.png"))
        assert not errors, errors
        report = {
            "browser": "Chromium/Chrome via Playwright",
            "paid_ai_calls": 0,
            "javascript_errors": errors,
            "cached_edit_isolation": True,
            "release_blocked_without_new_review": True,
            "library_and_brand_pages": True,
            "mobile_width": 390,
            "mobile_horizontal_overflow": overflow,
        }
        (OUT / "gui-smoke.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        context.close()
        browser.close()
        print(json.dumps(report))


if __name__ == "__main__":
    main()
