import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    for edition in ["live", "offline", "hosted"]:
        page = b.new_page(
            reduced_motion="reduce", viewport={"width": 1280, "height": 850}
        )
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        if edition == "hosted":

            def serve(route):
                path = route.request.url.split("game.test/")[1] or "index.html"
                route.fulfill(path="game-web/" + path)

            page.route("https://game.test/**", serve)
        page.goto(
            {
                "live": "http://localhost:7855",
                "offline": Path("game-dist/spot-the-tumor.html").resolve().as_uri(),
                "hosted": "https://game.test/",
            }[edition]
        )
        expect(page.locator("#hint")).to_have_text("Tap the tumor")
        page.click("#sound")
        expect(page.locator("#sound")).to_have_attribute("aria-label", "Enable sound")
        page.click("#sound")
        page.click("#rules")
        page.click("#resume")
        assert (
            page.locator(
                'header a[href="https://github.com/Dylancouzon/spot-the-tumor"]'
            ).count()
            == 1
        )
        assert (
            page.locator(
                'header a[href="https://huggingface.co/google/embeddinggemma-biomed"]'
            ).count()
            == 1
        )
        assert page.locator(".ref,#end,#save,#share").count() == 0
        page.click(".proof")
        page.click("#sensitivityReport summary")
        expect(page.locator("#dots i")).to_have_count(500)
        expect(page.locator("#accuracy")).to_have_text("73.2%")
        expect(page.locator(".estimate .track")).to_have_count(5)
        expect(page.locator("#matches .stain")).to_have_count(11)
        assert page.locator("[data-panel]").count() == 0
        for case in range(47):
            expect(page.locator("#patchID")).to_have_text(f"Case {case + 1} / 47")
            page.locator("#nextPatch").evaluate("(el)=>el.click()")
        expect(page.locator("#patchID")).to_have_text("Case 1 / 47")
        page.focus("#budget")
        page.keyboard.press("End")
        expect(page.locator("#reached")).to_have_text("42")
        page.click("#showMiss")
        expect(page.locator("#overlap")).to_have_text("Tumor missed")
        page.select_option("#editions", "low")
        expect(page.locator("#accuracy")).to_have_text("61.4%")
        expect(page.locator("#dots .tp")).to_have_count(124)
        page.click("#more")
        expect(page.locator("#dots .tp")).to_have_count(164)
        expect(page.locator("#dots .fp")).to_have_count(238)
        page.click("#less")
        page.focus("#cut")
        page.keyboard.press("End")
        expect(page.locator("#dots .tp")).to_have_count(0)
        page.keyboard.press("Home")
        expect(page.locator("#dots .fp")).to_have_count(318)
        page.click("#default")
        expect(page.locator("#dots .fn")).to_have_count(58)
        page.click("#methods summary")
        with page.expect_download() as measurements:
            page.click("#raw")
        results = json.loads(measurements.value.path().read_text())
        assert (
            all(len(results[v]["records"]) == 500 for v in ["baseline", "low", "high"])
            and len(results["patch"]["records"]) == 2048
        )
        page.click("#methods summary")
        page.click("#gameNotes summary")
        page.click("#method")
        page.click("#resume")
        page.click(".paperHead a")
        for w, h in [
            (1280, 850),
            (1440, 900),
            (390, 844),
            (375, 667),
            (432, 768),
            (360, 800),
        ]:
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(80)
            sw, sh = page.evaluate(
                "[document.body.scrollWidth,document.body.scrollHeight]"
            )
            print(edition, w, h, sw, sh, flush=True)
            assert sw <= w
            if edition == "live":
                page.screenshot(path=f"/tmp/g-{w}.jpg", full_page=True)
        if edition == "live":
            for panel in ["patches", "sampling", "slides"]:
                page.locator("#" + panel).scroll_into_view_if_needed()
                expect(page.locator("#" + panel)).to_be_visible()
                assert page.evaluate("document.body.scrollWidth<=innerWidth")
            page.click(".paperHead a")
        page.set_viewport_size({"width": 1280, "height": 850})
        page.wait_for_timeout(120)
        page.click("#in")
        page.click("#reset")
        page.locator("#slide").focus()
        page.keyboard.press("ArrowRight")
        page.click("#restart")
        assert not page.locator("#submit,#skip,#toggle").count()
        page.evaluate("""() => {
        const canvas=document.getElementById("slide");
        window.tapTimes=[];
        canvas.addEventListener("pointerup",()=>{
          const t=performance.now();
          requestAnimationFrame(()=>window.tapTimes.push(performance.now()-t));
        },true)
        }""")
        if edition != "live":
            page.clock.install()
        for i, (x, y) in enumerate(
            [(0.51, 0.50), (0.69, 0.16), (0.5, 0.49), (0.4, 0.5)]
        ):
            expect(page.locator("#hint")).to_have_text("Tap the tumor")
            box = page.locator("#slide").bounding_box()
            page.mouse.click(box["x"] + x * box["width"], box["y"] + y * box["height"])
            expect(page.locator("aside.revealed")).to_be_visible(timeout=600)
            print(i, page.inner_text("#copy"), flush=True)
            if i == 0:
                page.click("#pause")
                expect(page.locator("#pause")).to_have_attribute("aria-label", "Resume")
                page.click("#pause")
            if edition != "live":
                page.clock.run_for(2000)
            if i < 3:
                expect(page.locator("#stamp")).to_have_text(
                    f"Round 0{i + 2} / 04", timeout=7000
                )
        expect(page.locator("#again")).to_be_visible(timeout=3000)
        page.wait_for_function(
            "Math.abs(document.querySelector('#stats').getBoundingClientRect().top)<3",
            timeout=3000,
        )
        expect(page.locator("#ai")).to_have_text("3")
        print(edition, page.evaluate("window.tapTimes"), flush=True)
        page.click("#again")
        expect(page.locator("#ai")).to_have_text("0")
        assert not errors, errors
        page.close()
    page = b.new_page(
        viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True
    )
    page.goto("http://localhost:7855")
    page.wait_for_function(
        "document.querySelector('#hint').textContent.startsWith('Tap')"
    )
    page.evaluate(
        """document.querySelector('#slide').addEventListener('pointerup',()=>{let t=performance.now();requestAnimationFrame(()=>window.delay=performance.now()-t)},true)"""
    )
    page.tap("#slide")
    expect(page.locator("aside.revealed")).to_be_visible(timeout=600)
    page.wait_for_timeout(120)
    print("mobile frame", page.evaluate("window.delay"))
    expect(page.locator("#stamp")).to_have_text("Round 02 / 04", timeout=6500)
    for i in range(2, 5):
        expect(page.locator("#stamp")).to_have_text(f"Round 0{i} / 04", timeout=5000)
        expect(page.locator("#hint")).to_have_text("Tap the tumor")
        page.tap("#slide")
    page.wait_for_function(
        "Math.abs(document.querySelector('#stats').getBoundingClientRect().top)<3",
        timeout=5000,
    )
    b.close()
