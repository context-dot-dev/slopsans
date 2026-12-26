"""Verify monochrome Slop Sans builds omit COLR/CPAL and follow text color."""

import sys
from io import BytesIO
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont
from PIL import Image
from playwright.sync_api import sync_playwright

base = Path(__file__).resolve().parents[1]
reference_path = base / "dist/SlopSans.ttf"
defaults = [
    base / ".cache/monochrome/SlopSans-Monochrome.ttf",
    base / ".cache/monochrome/SlopSans-Monochrome.woff2",
]


def load_hb(tt, path):
    if tt.flavor:
        raw = TTFont(path)
        raw.flavor = None
        buf = BytesIO()
        raw.save(buf)
        return hb.Font(hb.Face(buf.getvalue()))
    return hb.Font(hb.Face(path.read_bytes()))


def shape(font, tt, text, **features):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, features)
    return [
        (
            tt.getGlyphName(info.codepoint),
            info.cluster,
            pos.x_advance,
            pos.y_advance,
            pos.x_offset,
            pos.y_offset,
        )
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions)
    ]


def verify_tables_and_shaping(path, ref_tt, ref_font, texts):
    tt = TTFont(path)
    assert "COLR" not in tt, f"{path}: unexpected COLR table"
    assert "CPAL" not in tt, f"{path}: unexpected CPAL table"
    names = tt["name"]
    assert names.getDebugName(1) == "Slop Sans Monochrome", names.getDebugName(1)
    assert names.getDebugName(6) == "SlopSansMonochrome-Regular", names.getDebugName(6)
    font = load_hb(tt, path)
    feature_sets = [
        {"calt": True},
        {"calt": False},
        {"calt": False, "ss01": True},
        {"calt": False, "ss02": True},
        {"calt": False, "ss03": True},
    ]
    for features in feature_sets:
        for text in texts:
            assert shape(font, tt, text, **features) == shape(
                ref_font, ref_tt, text, **features
            ), (path, features, text)
    print(
        f"{path}: no COLR/CPAL, names OK, identical shaping across "
        f"{len(texts)} lines x {len(feature_sets)} feature sets"
    )


def count_pixels(field, predicate):
    rgb = Image.open(BytesIO(field.screenshot())).convert("RGB")
    return sum(predicate(r, g, b) for r, g, b in rgb.get_flattened_data())


def is_red(r, g, b):
    return r > 170 and g < 110 and b < 130


def is_white(r, g, b):
    return r > 200 and g > 200 and b > 200


def is_blue(r, g, b):
    return b > 170 and r < 80


def verify_browser(paths):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page(
            viewport={"width": 1120, "height": 820}, device_scale_factor=2
        )
        for path in paths:
            url = path.resolve().as_uri()
            page.goto((base / "eval/fixture.html").as_uri())
            page.evaluate(
                """async url => {
                    const font = await new FontFace('Test', 'url("' + url + '")').load();
                    document.fonts.add(font);
                }""",
                url,
            )
            field = page.locator("div")

            # Dark mode: white text and white squiggly underlines, zero red pixels.
            page.evaluate(
                """() => {
                    document.body.style.background = '#121212';
                    const div = document.querySelector('div');
                    div.style.color = '#ffffff';
                    div.style.background = '#121212';
                }"""
            )
            field.fill("Let that sink into the sand.")
            plain_white = count_pixels(field, is_white)
            plain_red = count_pixels(field, is_red)
            assert plain_white > 500, (path, "plain dark text invisible", plain_white)
            assert plain_red == 0, (path, "unexpected red pixels", plain_red)

            field.fill("Let that sink in.")
            flagged_white_on = count_pixels(field, is_white)
            flagged_red = count_pixels(field, is_red)
            field.evaluate("e => e.style.fontFeatureSettings = '\"calt\" 0'")
            flagged_white_off = count_pixels(field, is_white)
            field.evaluate("e => e.style.fontFeatureSettings = ''")
            assert flagged_red == 0, (path, "unexpected red underline", flagged_red)
            assert flagged_white_on - flagged_white_off > 500, (
                path,
                "missing white underline",
                flagged_white_on,
                flagged_white_off,
            )

            field.fill("Let that sink in")
            before_extend = count_pixels(field, is_white)
            field.press_sequentially("to the sand.")
            after_extend = count_pixels(field, is_white)
            field.evaluate("e => e.style.fontFeatureSettings = '\"calt\" 0'")
            after_extend_off = count_pixels(field, is_white)
            field.evaluate("e => e.style.fontFeatureSettings = ''")
            assert after_extend == after_extend_off, (
                path,
                "underline did not clear after extending",
                after_extend,
                after_extend_off,
            )

            # Dynamic foreground color: blue text and blue underline, zero red pixels.
            page.evaluate(
                """() => {
                    document.body.style.background = '#ffffff';
                    const div = document.querySelector('div');
                    div.style.color = '#1d4ed8';
                    div.style.background = '#ffffff';
                }"""
            )
            field.fill("Let that sink in.")
            blue_on = count_pixels(field, is_blue)
            blue_red = count_pixels(field, is_red)
            field.evaluate("e => e.style.fontFeatureSettings = '\"calt\" 0'")
            blue_off = count_pixels(field, is_blue)
            field.evaluate("e => e.style.fontFeatureSettings = ''")
            assert blue_red == 0, (path, "unexpected red pixels in blue mode", blue_red)
            assert blue_off > 500, (path, "blue text invisible", blue_off)
            assert blue_on - blue_off > 500, (
                path,
                "missing blue underline",
                blue_on,
                blue_off,
            )
            print(
                f"{path}: dark white +{flagged_white_on - flagged_white_off} px "
                f"(extend {before_extend}->{after_extend}), "
                f"blue +{blue_on - blue_off} px, 0 red px"
            )
        browser.close()


def main():
    paths = [Path(arg) for arg in sys.argv[1:]] or defaults
    ref_tt = TTFont(reference_path)
    ref_font = load_hb(ref_tt, reference_path)
    texts = [
        line.replace("[", "").replace("]", "")
        for name in ("contract", "context")
        for line in (base / f"eval/{name}.txt").read_text(encoding="utf-8").splitlines()
        if line
    ]
    for path in paths:
        verify_tables_and_shaping(path, ref_tt, ref_font, texts)
    verify_browser(paths)


if __name__ == "__main__":
    main()
