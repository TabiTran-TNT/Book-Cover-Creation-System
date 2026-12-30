"""Records real GUI interactions without cuts. Does not fabricate generation or QA."""

import argparse, json, shutil, time
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence"


def save_project(page, name):
    p = page.evaluate("state.project")
    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=True)
    response = page.request.get(f'http://127.0.0.1:8765/api/projects/{p["id"]}/image')
    (folder / "cover.png").write_bytes(response.body())
    (folder / "project.json").write_text(
        json.dumps(p, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    audit = page.request.get(f'http://127.0.0.1:8765/api/projects/{p["id"]}/audit').json()
    (folder / "audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        name,
        p["id"],
        "revision",
        p["revision"],
        "technical",
        p["qa"]["technical_pass"],
        "release",
        p["qa"]["release_allowed"],
        flush=True,
    )
    return p


def wait_job(page):
    # Poll actual state; no skipped time in video.
    for i in range(600):
        page.wait_for_timeout(1000)
        data = page.evaluate(
            '({job:state.job,project:state.project?.id,message:document.querySelector("#toast").textContent})'
        )
        if i % 20 == 0:
            print(
                "Waiting",
                i,
                "seconds;",
                page.locator("#job-step").inner_text().encode("ascii", "backslashreplace").decode(),
                flush=True,
            )
        if not data["job"]:
            if not data["project"]:
                raise RuntimeError(data["message"])
            return
    raise TimeoutError("Generation did not finish in 10 minutes")


def record(part):
    with sync_playwright() as pw:
        chrome = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
        browser = pw.chromium.launch(
            **({"executable_path": str(chrome)} if chrome.exists() else {}), headless=True
        )
        context = browser.new_context(
            viewport={"width": 1600, "height": 1050},
            record_video_dir=str(OUT / "videos" / "raw"),
            record_video_size={"width": 1600, "height": 1050},
            device_scale_factor=1,
        )
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("http://127.0.0.1:8765")
        page.wait_for_function("state.books.length===2")
        video = page.video
        try:
            if part in ("first", "second"):
                sid = "speaking-june-2026" if part == "first" else "writing-may-2026"
                page.locator("#sample-select").select_option(sid)
                page.wait_for_timeout(1800)
                page.locator("#generate").click()
                page.wait_for_timeout(800)
                page.evaluate("window.scrollTo(0,0)")
                wait_job(page)
                page.wait_for_timeout(2200)
                page.screenshot(path=str(OUT / f"{part}-generated-gui.png"), full_page=True)
                p = save_project(
                    page, "01-speaking-before" if part == "first" else "04-writing-second-book"
                )
                if part == "first":
                    (OUT / "first-project-id.txt").write_text(p["id"])
                    page.locator("#edit-field").select_option("edition")
                    page.locator("#edit-value").fill("06/2026")
                    page.wait_for_timeout(1200)
                    page.locator("#save-edit").click()
                    page.wait_for_function("state.project.revision===2")
                    page.wait_for_timeout(1800)
                    save_project(page, "02-speaking-after-detail")
                    page.locator('[data-editor="quality"]').click()
                    page.wait_for_timeout(1000)
                    page.locator("#run-qa").click()
                    page.wait_for_function(
                        'state.project.vision.status!=="not_run"', timeout=180000
                    )
                    page.wait_for_timeout(1500)
                    save_project(page, "02-speaking-after-detail")
                    page.screenshot(path=str(OUT / "first-after-edit-gui.png"), full_page=True)
            elif part == "brand":
                pid = (OUT / "first-project-id.txt").read_text().strip()
                page.evaluate("async pid=>showProject(await api('/projects/'+pid))", pid)
                page.wait_for_timeout(1000)
                page.locator('[data-page="brand"]').click()
                page.wait_for_timeout(1800)
                page.locator("#palette-speaking-top").fill("#8D3D20")
                page.locator("#palette-speaking-bottom").fill("#492516")
                page.wait_for_timeout(1000)
                page.locator("#save-brand").click()
                page.wait_for_function("state.brand.version>1")
                page.wait_for_timeout(1500)
                page.screenshot(path=str(OUT / "brand-settings-gui.png"), full_page=True)
                page.locator('[data-page="studio"]').click()
                page.locator("#apply-brand").click()
                page.wait_for_function("state.project.render.brand_version>1")
                page.wait_for_timeout(2000)
                save_project(page, "03-speaking-after-brand")
                page.locator('[data-editor="quality"]').click()
                page.locator("#run-qa").click()
                page.wait_for_function('state.project.vision.status!=="not_run"', timeout=180000)
                page.wait_for_timeout(2000)
                save_project(page, "03-speaking-after-brand")
                page.screenshot(path=str(OUT / "brand-applied-gui.png"), full_page=True)
            elif part in ("qa", "qa-speaking"):
                destination = (
                    "04-writing-second-book" if part == "qa" else "03-speaking-after-brand"
                )
                selected = json.loads(
                    (OUT / destination / "project.json").read_text(encoding="utf-8")
                )
                page.evaluate("async pid=>showProject(await api('/projects/'+pid))", selected["id"])
                page.locator('[data-editor="quality"]').click()
                page.wait_for_timeout(2000)
                page.locator("#run-qa").click()
                page.wait_for_function(
                    '!document.querySelector("#run-qa").disabled', timeout=180000
                )
                page.wait_for_timeout(1800)
                save_project(page, destination)
                page.screenshot(path=str(OUT / (part + "-rechecked-gui.png")), full_page=True)
            if errors:
                raise RuntimeError("Browser errors: " + repr(errors))
            print("Browser JS errors:", len(errors), flush=True)
        finally:
            context.close()
            path = Path(video.path())
            target = OUT / "videos" / f"{part}-uncut.webm"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            browser.close()
            print("Video saved:", str(target), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("part", choices=["first", "brand", "second", "qa", "qa-speaking"])
    record(parser.parse_args().part)
