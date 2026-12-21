"""Optional end-to-end checks. Run with Playwright and a local Chrome installation."""
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright
from test_evaluation import ROOT, cable, ev
from build_site import site_files


class Pages(SimpleHTTPRequestHandler):
    def do_GET(self):
        if not self.path.startswith("/real2sim-solver/"):
            return self.send_error(404)
        self.path = self.path[len("/real2sim-solver"):]
        super().do_GET()

    def log_message(self, *args):
        pass


def check(browser, url, width):
    p = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    p.set_default_timeout(7000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)

    def layout():
        assert p.evaluate("document.documentElement.scrollWidth") <= width, (width, p.url)

    p.goto(url)
    layout()
    if width < 600:
        p.click("#menu")
    p.click('#nav a[href="#workflow"]')
    p.click('[data-stage="08"]')
    p.wait_for_selector("#step-08")
    assert p.is_visible("#step-08") and not p.is_visible("#step-01")
    assert p.locator("#step-08 details").count() == 4
    for select in p.locator("#filters select").all():
        select.select_option(index=1)
    assert p.is_visible(".entry")
    p.click("#filters button")
    p.wait_for_function("Array.from(document.querySelectorAll('#filters select')).every(e => !e.value)")
    p.click('.mini a[href$="#score-13"]')
    p.wait_for_selector("#score-13[open]")
    assert p.locator("#score-13 .answer").count() == 4
    assert p.locator(".finding").count() == 14
    layout()
    p.goto(url + "#comparison")
    p.wait_for_url("**/case-C10.html#comparison")
    p.locator("#angle").fill("55")
    p.click("#match")
    assert p.inner_text("#old-angle") == "34.9°" and p.inner_text("#new-angle") == "65.7°"
    p.locator("[data-clip]").nth(1).click()
    assert p.locator("video[data-movie]:visible").count() == 1
    p.locator("video[data-movie]:visible").evaluate("v => {v.muted = true; return v.play()}")
    p.wait_for_function("Array.from(document.querySelectorAll('video')).some(v => !v.paused && v.currentTime > 0)")
    p.goto(url + "evaluate.html")
    layout()
    p.click("#submit button")
    assert "Case ID" in p.inner_text("#issues")
    doc = cable()
    doc["answers"]["01.1"].update(status="pass", reason="Explicit task", evidence_ids=["paper"])
    doc["answers"]["13.1"].update(status="missing", reason="Undisclosed", action="Release logs")
    def upload(data):
        p.set_input_files("#import", {"name":"RJ45.json","mimeType":"application/json",
                                      "buffer":json.dumps(data).encode()})
    upload(doc)
    p.wait_for_selector("#notice:text('Imported')")
    upload(dict(doc, score=100))
    p.wait_for_selector("#notice:text('Import failed')")
    p.select_option('[data-q="01.2"] select', "fail")
    p.locator('[data-q="01.2"] textarea').first.fill("Counterexample")
    p.locator('[data-q="01.2"] textarea').last.fill("Revise")
    assert "1/56" in p.inner_text("#coverage")
    p.locator('[data-q="01.2"] input').check()
    doc["answers"]["01.2"].update(status="fail", reason="Counterexample", action="Revise", evidence_ids=["paper"])
    p.reload()
    layout()
    with p.expect_download() as download:
        p.click("#submit button")
    saved = json.loads(Path(download.value.path()).read_text())
    assert saved == doc
    scores = ev.assess(saved)["scores"]
    assert f"{scores['covered']}/56" in p.inner_text("#coverage")
    for n, values in scores["steps"].items():
        assert f"{n} · {values['percent']:g}%" in p.inner_text("#preview")
    assert [s.split(" · ")[0] for s in p.locator("#preview strong").all_text_contents()] == list(scores["phases"])
    for name, values in scores["phases"].items():
        assert f"{name} · {values['passed']}/{values['total']}" in p.inner_text("#preview")
    assert not errors, errors
    print(f"OK · {width}px · navigation, gallery, exhibits, JSON round trip and Python parity")
    p.close()


def mixed_gallery(browser, url):
    """Exercise all filters with two in-memory cases. Never write to the published site."""
    with TemporaryDirectory() as folder:
        for item in [cable(), ev.parse("evaluations/C10.json")]:
            (Path(folder) / (item["id"] + ".json")).write_text(json.dumps(item))
        page = site_files(Path(folder))["index.html"]
    p = browser.new_page(reduced_motion="reduce")
    p.route(url, lambda route: route.fulfill(content_type="text/html", body=page))
    p.goto(url)
    assert p.locator(".entry:visible").count() == 2
    for key, value in [("task","Assembly"), ("mechanisms","Latch"), ("solvers","Unknown"),
                       ("evidence_types","method"), ("tier_label","Unverified")]:
        p.select_option(f'#filters [name="{key}"]', value)
        assert "RJ45" in p.inner_text(".entry:visible")
        p.click("#filters button")
        p.wait_for_selector("#count:text('2 cases')")
    p.select_option('#filters [name="task"]', "Assembly")
    p.select_option('#filters [name="mechanisms"]', "Folding")
    assert "No matches" in p.inner_text("#count")
    p.close()
    print("OK · multi-case filtering and empty state")


if __name__ == "__main__":
    assert Path.cwd() == ROOT
    with ThreadingHTTPServer(("127.0.0.1", 0), Pages) as server, sync_playwright() as api:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = api.chromium.launch(channel="chrome")
        url = f"http://127.0.0.1:{server.server_port}/real2sim-solver/"
        for width in (1440, 390):
            check(browser, url, width)
        mixed_gallery(browser, url)
        browser.close()
        server.shutdown()
