"""Real Chrome editing, raster, and font loading checks on local files."""

import sys
from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

base = Path(__file__).resolve().parents[1]
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    page = browser.new_page(
        viewport={"width": 1120, "height": 820}, device_scale_factor=2
    )
    for file in sys.argv[1:] or ["dist/SlopSans.woff2", "dist/SlopSans.ttf"]:
        url = (base / file).as_uri()
        page.goto((base / "eval/fixture.html").as_uri())
        page.evaluate(
            """async url=>{
            const font=await new FontFace('Test', 'url("'+url+'")').load()
            document.fonts.add(font)
        }""",
            url,
        )
        field = page.locator("div")

        def capture(field=field):
            im = Image.open(BytesIO(field.screenshot())).convert("RGB")
            return sum(
                r > 170 and g < 110 and b < 130 for r, g, b in im.get_flattened_data()
            )

        field.press_sequentially("Let that sink i")
        assert capture() == 0
        field.press("n")
        count = capture()
        print(file, count, "red pixels")
        assert count > 500
        field.press("Backspace")
        assert capture() == 0
        for text, flag in [
            ("delve into the cave", False),
            ("delve into the intricacies of innovation", True),
            ("It’s not just a tool, it’s a movement.", True),
            ("Let that sink inside.", False),
        ]:
            field.fill(text)
            assert (capture() > 500) == flag, text
            assert field.inner_text() == text
            field.evaluate("e=>e.style.fontFeatureSettings='\"calt\" 0'")
            assert capture() == 0
            field.evaluate("e=>e.style.fontFeatureSettings=''")
    if not sys.argv[1:]:
        page = browser.new_page(device_scale_factor=1)
        page.goto((base / "dist/index.html").as_uri())
        page.evaluate("document.fonts.ready")
        assert page.locator("#editor").evaluate("""e=>{
            const style = getComputedStyle(e)
            return style.fontKerning === 'normal' && parseFloat(style.fontSize) <= 18
        }""")
        for size in [1120, 390]:
            page.set_viewport_size({"width": size, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.screenshot(path=str(base / f"eval/demo-{size}.png"), full_page=False)
        page.goto((base / "dist/index.html").as_uri() + "#film")
        page.wait_for_function(
            "document.querySelector('video')?.readyState >= 1", timeout=4500
        )
        assert page.locator("video").is_visible()
        assert abs(page.locator("video").evaluate("v=>v.duration") - 24) < 0.1
        page.get_by_text("Watch the launch film", exact=False).first.click()
        assert not page.locator("video").is_visible()
        page.get_by_role("button", name="Post", exact=True).click()
        assert "We’re thrilled to announce" in page.get_by_role("textbox").inner_text()
        with page.expect_download() as event:
            page.get_by_text("Download TTF").click()
        assert (
            event.value.path().read_bytes() == (base / "dist/SlopSans.ttf").read_bytes()
        )
    browser.close()
