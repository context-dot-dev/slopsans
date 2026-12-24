"""Exercise actual paste, editing, font shaping, mobile layout and video playback."""

from io import BytesIO
from pathlib import Path
import sys
from PIL import Image
from playwright.sync_api import expect, sync_playwright

url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3219"
out = Path(".cache/playground")
out.mkdir(exist_ok=True, parents=True)


def concurrent_drafts(browser):
    context = browser.new_context(viewport={"width": 1280, "height": 1800})
    first = context.new_page()
    second = context.new_page()
    try:
        first.goto(url)
        title = first.get_by_label("Document title")
        body = first.get_by_role("textbox", name="Document body")
        title.fill("Concurrent draft")
        body.fill("Initial version")
        first.wait_for_function("""() => {
            const draft = JSON.parse(localStorage.getItem('slop.draft.' + localStorage.getItem('slop.current')));
            return draft?.title === 'Concurrent draft'
                && draft.content.content[0].content[0].text === 'Initial version';
        }""")
        second.goto(url)
        other_title = second.get_by_label("Document title")
        other_body = second.get_by_role("textbox", name="Document body")
        expect(other_title).to_have_value("Concurrent draft")
        expect(other_body).to_have_text("Initial version")
        body.fill("Version A")
        first.wait_for_function("""() => {
            const draft = JSON.parse(localStorage.getItem('slop.draft.' + localStorage.getItem('slop.current')));
            return draft?.content.content[0].content[0].text === 'Version A';
        }""")
        other_body.fill("Version B")
        expect(other_title).to_have_value("Concurrent draft (copy)")
        second.reload()
        expect(other_title).to_have_value("Concurrent draft (copy)")
        expect(other_body).to_have_text("Version B")
        second.get_by_role("button", name="Drafts", exact=True).click()
        original = second.get_by_role("button", name="Concurrent draft", exact=True)
        copy = second.get_by_role("button", name="Concurrent draft (copy)", exact=True)
        expect(original).to_be_visible()
        expect(copy).to_be_visible()
        original.click()
        expect(other_title).to_have_value("Concurrent draft")
        expect(other_body).to_have_text("Version A")
        second.get_by_role("button", name="Drafts", exact=True).click()
        copy.click()
        expect(other_title).to_have_value("Concurrent draft (copy)")
        expect(other_body).to_have_text("Version B")
    finally:
        context.close()


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    concurrent_drafts(browser)
    page = browser.new_page(permissions=["clipboard-read", "clipboard-write"])
    page.set_default_timeout(5500)
    page.goto(url)
    box = page.get_by_role("textbox", name="Document body")
    box.wait_for()
    page.wait_for_function(
        "document.activeElement===document.querySelector('[contenteditable=true]')"
    )
    assert box.inner_text().strip() == ""
    assert box.evaluate("e=>getComputedStyle(e).fontKerning==='normal'")
    page.evaluate("document.fonts.ready")
    assert page.evaluate("document.fonts.check('26px Slop')")
    requests = []
    page.on("request", lambda req: requests.append(req.url))
    page.evaluate("navigator.clipboard.writeText('Let that sink in')")
    box.press("ControlOrMeta+v")
    assert box.inner_text().strip() == "Let that sink in"

    def red():
        image = Image.open(BytesIO(box.screenshot())).convert("RGB")
        return sum(
            r > 170 and g < 130 and b < 140 for r, g, b in image.get_flattened_data()
        )

    assert red() > 50
    box.press_sequentially("to the sand.")
    assert red() == 0
    box.press("ControlOrMeta+a")
    box.press("Backspace")
    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    click("Examples")
    click("Phrase contrast")
    assert red() > 50
    text = box.inner_text().strip()
    toggle = page.get_by_role("switch")
    toggle.click()
    assert red() == 0 and box.inner_text().strip() == text
    toggle.click()
    assert red() > 50
    assert not requests, requests
    for w, h in [(1280, 800), (390, 844), (320, 630)]:
        page.set_viewport_size({"width": w, "height": h})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert box.evaluate("""e => {
            const s = getComputedStyle(e);
            const size = parseFloat(s.fontSize);
            return size >= 16 && size <= 18 && parseFloat(s.lineHeight) >= size * 1.5
                && e.clientWidth <= 720;
        }""")
        assert page.get_by_text("10 words", exact=True).is_visible()
        page.screenshot(path=out / f"example-{w}.png")
    box.fill(
        (
            "In today's fast-paced world, it is essential to leverage cutting-edge technology "
            "to unlock the full potential of your business. "
        )
        * 10
    )
    signal = page.locator("output")
    signal.get_by_text("Strong AI-style signal", exact=False).wait_for()
    assert "160" in signal.inner_text()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.screenshot(path=out / "long-320.png")
    assert not requests, requests
    box.fill("Here’s the thing.\n" * 350)
    assert page.get_by_text("1,050 words", exact=True).is_visible()
    assert box.evaluate("e=>e.parentElement.parentElement.scrollHeight>e.parentElement.parentElement.clientHeight")
    click("Drafts")
    click("New draft")
    assert box.inner_text().strip() == ""
    assert not signal.is_visible()
    page.set_viewport_size({"width": 1280, "height": 800})
    page.screenshot(path=out / "blank.png")
    title = page.get_by_label("Document title")
    title.fill("My draft")
    box.fill("Let that sink in. A second sentence.")
    box.press("ControlOrMeta+a")
    click("Bold")
    assert box.locator("strong").count() == 1
    click("Undo")
    assert box.locator("strong").count() == 0
    click("Redo")
    page.reload()
    box.locator("strong").wait_for()
    assert title.input_value() == "My draft"
    click("Find and replace")
    page.get_by_placeholder("Find", exact=True).fill("second")
    page.get_by_placeholder("Replace with").fill("third")
    click("Replace all")
    click("Close search")
    assert "third sentence" in box.inner_text()
    click("Export")
    with page.expect_download() as md:
        click("Markdown")
    assert "**Let that sink in. A third sentence.**" in md.value.path().read_text()
    for label in ["Launch post", "Work email", "Personal essay", "Product update"]:
        click("Examples")
        click(label)
        assert len(box.inner_text().split()) >= 45
        page.screenshot(path=out / (label + ".png"))
    click("Drafts")
    click("My draft")
    assert "third sentence" in box.inner_text()
    click("Drafts")
    page.locator('input[type=file]').set_input_files(
        {"name": "notes.md", "mimeType": "text/markdown", "buffer": b"## Heading"})
    box.locator("h2").wait_for()
    click("Drafts")
    page.once("dialog", lambda d: d.accept())
    click("Delete current draft")
    assert title.input_value() != "notes"
    click("Export")
    with page.expect_download() as event:
        page.get_by_role("link", name="Download font").click()
    assert event.value.path().read_bytes() == Path("dist/SlopSans.ttf").read_bytes()
    page.goto(url + "/film")
    page.locator("video").evaluate("v=>{v.muted=true;return v.play()}")
    page.wait_for_function("document.querySelector('video').currentTime>0.25")
    assert page.evaluate("document.querySelector('video').duration") == 74
    browser.close()
