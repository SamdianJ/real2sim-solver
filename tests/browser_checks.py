"""Optional end-to-end checks. Run with Playwright and a local Chrome installation."""
import json
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright
from test_evaluation import CLEAN, ROOT, cable, ev, material
from build_site import site_files


class Pages(SimpleHTTPRequestHandler):
    def do_GET(self):
        if not self.path.startswith("/real2sim-solver/"):
            return self.send_error(404)
        self.path = self.path[len("/real2sim-solver"):]
        # Chrome seeks in MP4s with range requests, as served by Pages.
        request = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        if request and self.path.endswith(".mp4"):
            path = Path(self.translate_path(self.path))
            size = path.stat().st_size
            start, end = int(request[1]), min(size - 1, int(request[2] or size - 1))
            if not 0 <= start <= end:
                return self.send_error(416)
            self.send_response(206)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            with path.open("rb") as film:
                film.seek(start)
                self.wfile.write(film.read(end - start + 1))
            return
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
    if width < 600:
        p.click("#menu")
    p.click('#nav a[href="#gallery"]')
    assert not p.is_visible(".mini")
    picks = p.locator(".case-picker button")
    assert picks.count() == p.locator(".entry").count()
    for pick in picks.all():
        pick.click()
        card = p.locator(".entry:visible")
        assert card.get_attribute("id") == pick.get_attribute("aria-controls")
        assert pick.get_attribute("aria-pressed") == "true"
        movie = card.locator('[data-film-panel="comparison"] video')
        movie.evaluate("v=>{v.muted=true;return v.play()}")
        p.wait_for_function("v=>v.currentTime > 0",arg=movie.element_handle())
        assert p.evaluate("Array.from(document.querySelectorAll('.entry[hidden] video')).every(v => v.paused)")
        layout()
    p.click('.case-picker [aria-controls="gallery-C10"]')
    def watch_comparison():
        film = p.locator('.case-film:has(#film-C10-comparison)')
        movie = film.locator('[data-film-panel="comparison"] video')
        assert movie.is_visible()
        p.wait_for_function("v => v.readyState >= 1",arg=movie.element_handle())
        assert movie.evaluate('v=>[v.videoWidth,v.videoHeight,v.duration]') == [908,508,24]
        for start in [14, 6, 0]:
            film.locator(f'[data-seek="{start}"]').click()
            p.wait_for_function("""([v,t]) => !v.seeking && !v.paused && v.currentTime >= t && v.currentTime < t+2""",
                                arg=[movie.element_handle(),start])
        film.locator('[data-film-mode="mechanism"]').click()
        assert movie.evaluate("v=>v.paused") and not movie.is_visible()
        mechanism = film.locator('[data-film-panel="mechanism"] video')
        p.wait_for_function("v=>v.readyState>=2",arg=mechanism.element_handle(),timeout=2500)
        mechanism.evaluate("v=>{v.muted=true;return v.play()}")
        p.wait_for_function("v=>v.currentTime > 0",arg=mechanism.element_handle())
        layout()
        film.locator('[data-film-mode="comparison"]').click()
        assert mechanism.evaluate("v=>v.paused") and movie.is_visible()
    watch_comparison()
    p.click(".filter-panel summary")
    stone = p.locator('.entry:has(#film-C10-comparison)')
    # Pick a combination that belongs to one actual case, even in a mixed Gallery.
    fields = json.loads(stone.get_attribute("data-filters"))
    for select, field in zip(p.locator("#filters select").all(), fields, strict=True):
        select.select_option(field[0] if isinstance(field, list) else field)
    assert stone.is_visible()
    p.click("#filters button")
    p.wait_for_function("Array.from(document.querySelectorAll('#filters select')).every(e => !e.value)")
    stone.locator(".score-drawer summary").click()
    assert p.locator(".mini a:visible").count() == 14
    assert stone.locator(".phase-stats tbody tr").count() == 4
    assert stone.locator(".phase-stats td:visible").count() == 8
    pending = "AI pending" in stone.locator(".score-drawer summary").inner_text()
    assert stone.locator(".mini i:visible").count() == (14 if pending else 28)
    layout()
    p.click('.mini a[href$="#score-13"]')
    p.wait_for_selector("#score-13[open]")
    assert p.locator("#score-13 .evidence-row").count() == 4
    assert p.locator(".finding").count() == 14
    assert p.locator(".finding .round").count() == 28
    assert p.locator("#score-13 .verdicts .state").count() == (4 if pending else 8)
    if p.locator('.review-note a[href^="#q-"]').count():
        p.locator('.review-note a[href^="#q-"]').first.click()
        p.wait_for_selector(".finding[open] .evidence-row:target .ai-note")
        layout()
    watch_comparison()
    layout()
    p.goto(url + "#comparison")
    p.wait_for_url("**/case-C10.html#comparison")
    p.locator("#angle").fill("55")
    p.click("#match")
    p.wait_for_function("""document.querySelector('#joint-film').currentTime > 0 &&
                         !document.querySelector('#joint-film').seeking &&
                         document.querySelector('#old-angle').textContent === '34.9°' &&
                         document.querySelector('#new-angle').textContent === '65.7°'""")
    p.locator("[data-clip]").nth(1).click()
    assert p.locator("video[data-movie]:visible").count() == 1
    p.locator("video[data-movie]:visible").evaluate("v => {v.muted = true; return v.play()}")
    p.wait_for_function("Array.from(document.querySelectorAll('video')).some(v => !v.paused && v.currentTime > 0)")
    p.goto(url + "evaluate.html")
    layout()
    assert p.locator("#export").is_disabled()
    assert not p.locator("[data-q],select").count()
    p.on("dialog", lambda dialog: dialog.accept())
    p.click("#demo")
    assert "3/56" in p.inner_text("#coverage")
    assert p.locator('[id="result-01.1"] .state').text_content() == "Pass · 通过"
    assert p.locator('[id="result-01.3"] .state').text_content() == "None · 无"
    assert p.locator("#result-11\\.4 .state").text_content() == "None · 无"
    doc = cable()

    def upload(data):
        p.set_input_files("#import", {"name":"RJ45.json","mimeType":"application/json",
                                      "buffer":json.dumps(data).encode()})

    upload(dict(doc, score=100))
    p.wait_for_selector("#notice:text('could not')")
    assert p.locator("#export").is_disabled()
    no_film = dict(doc)
    no_film.pop("comparison_video")
    no_film["evidence"] = [material(success_replays=CLEAN)]
    upload(no_film)
    p.wait_for_selector("#issues:text('comparison_video')")
    assert p.locator("#export").is_disabled()
    assert "1/56" in p.inner_text("#coverage")
    p.fill("#comparison_video","javascript:bad")
    assert p.locator("#export").is_disabled()
    p.fill("#comparison_video","evidence/video/packing.mp4")
    assert p.locator("#export").is_enabled()
    p.click('[data-preview="comparison_video"]')
    p.wait_for_function("document.querySelector('#film-preview').duration===24")
    p.fill("#mechanism_video","evidence/video/packing.mp4")
    assert p.locator("#export").is_disabled()
    p.fill("#mechanism_video","evidence/stone/corner.mp4")
    assert p.locator("#export").is_enabled()
    assert json.loads(p.input_value("#bundle"))["mechanism_video"] == "evidence/stone/corner.mp4"
    p.fill("#mechanism_video","")
    assert "mechanism_video" not in json.loads(p.input_value("#bundle"))
    upload(doc)
    p.wait_for_selector("#notice:text('Imported')")
    assert p.input_value("#comparison_video") == doc["comparison_video"]
    assert "0/56" in p.inner_text("#coverage")
    doc["evidence"] = [
        material(success_replays=CLEAN, failure_replays=dict(CLEAN, violations=1),
                 prototype_response={"samples":3,"value":2,"unit":"mm"}),
        dict(material(launch_stability={"attempts":16,"stops":5},
                      learner_updates={"steps":100,"updates":3,"verified_updates":3},
                      training_scale={"worlds":32,"steps":100000,"seeds":3}), kind="rl_result"),
        dict(material(paired_throughput={"pairs":2,"baseline_per_s":12,"candidate_per_s":15}),kind="benchmark"),
        dict(material(held_out_policy=dict(scope="full_task", episodes=10, success=6, invalid=2,
                                          baseline_success=4,baseline_invalid=1,min_rate=0.7)),kind="rl_result"),
        dict(material(task_boundaries=CLEAN,expert_review=CLEAN),kind="protocol"),
        dict(material(operating_practice=CLEAN,expert_review=CLEAN),kind="expert_review",reviewer="Site engineer",reviewed_on="2026-12-20"),
        material(geometry_alignment={"samples":10,"unit":"mm","value":5,"min":0,"max":8}),
        dict(material(geometry_alignment={"samples":10,"unit":"mm","value":5,"min":0,"max":8}),kind="measurement"),
    ]
    p.set_input_files("#append", [{"name":f"log{i}.json", "mimeType":"application/json",
                                  "buffer":json.dumps(r).encode()} for i,r in enumerate(doc["evidence"])] +
                                  [{"name":"bad.json","mimeType":"application/json","buffer":b"["}])
    p.wait_for_selector("#notice:text('bad.json')")
    assert "10/56" in p.inner_text("#coverage")
    p.click("#preview button")
    assert p.locator("#inspection-01[open]").count() == 1
    p.reload()
    layout()
    with p.expect_download() as download:
        p.click("#export")
    saved = json.loads(Path(download.value.path()).read_text())
    assert saved == doc
    result = ev.assess(saved)
    labels = p.locator("#results .state").all_text_contents()
    assert labels == [ev.STATES[r["status"]]["label"] for r in result["findings"].values()]
    scores = result["scores"]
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
        for item in [dict(cable(), evidence=[dict(material(bench_samples=CLEAN),kind="measurement")]),
                     ev.parse("evaluations/C10.json")]:
            (Path(folder) / (item["id"] + ".json")).write_text(json.dumps(item))
        page = site_files(Path(folder))["index.html"]
    p = browser.new_page(reduced_motion="reduce")
    p.route(url, lambda route: route.fulfill(content_type="text/html", body=page))
    p.route("https://example.org/videos/insertion.mp4",lambda route: route.fulfill(
        path=str(ROOT / "evidence/video/packing.mp4"), content_type="video/mp4"))
    p.goto(url)
    assert p.locator(".case-picker button:visible").count() == 2
    assert p.locator(".entry:visible").count() == 1
    assert "AI pending" in p.inner_text(".entry:visible .score-drawer summary")
    p.click(".filter-panel summary")
    for key, value in [("task","Assembly"), ("mechanisms","Latch"), ("solvers","Unknown"),
                       ("evidence_types","measurement"), ("tier_label","Unverified")]:
        p.select_option(f'#filters [name="{key}"]', value)
        assert p.locator(".case-picker button:visible").count() == 1
        assert "RJ45" in p.inner_text(".entry:visible")
        p.click("#filters button")
        p.wait_for_selector("#count:text('2 cases')")
    p.select_option('#filters [name="task"]', "Assembly")
    p.select_option('#filters [name="mechanisms"]', "Folding")
    assert "No matches" in p.inner_text("#count")
    assert not p.locator(".case-picker button:visible, .entry:visible").count()
    p.click("#filters button")
    p.wait_for_selector("#count:text('2 cases')")
    assert p.locator(".entry:visible").count() == 1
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
