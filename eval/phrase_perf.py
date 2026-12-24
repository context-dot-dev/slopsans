"""Compare actual shaped output and paired shaping times against a reference TTF."""

import json
import random
import re
import statistics
import sys
import time
from pathlib import Path

import uharfbuzz as hb

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import build


def shape(font, text, enabled=True):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"calt": enabled})
    return buf


def output(buf):
    return [
        (g.codepoint, g.cluster, p.position)
        for g, p in zip(buf.glyph_infos, buf.glyph_positions)
    ]


def examples():
    words = sorted(set(build.phrases()) | set(build.learned_pairs()) | set(build.CUES))
    for word in words:
        yield word
        yield word.upper().replace("'", "’")
        yield "x" + word + "z"
        yield word + "s"
        yield word[:-1]
    for prefix, length, suffix in build.contrasts():
        for gap in ("x" * length, ("A -’" * length)[:length]):
            phrase = prefix + gap + suffix
            yield phrase
            yield phrase.upper().replace("'", "’")
            yield phrase + "s"
            yield "x" + phrase
            yield phrase[:-1]
    rng = random.Random(42)
    for _ in range(1000):
        yield " ".join(rng.choices(words, k=3))
    for name in ("contract", "context"):
        for line in Path(f"eval/{name}.txt").read_text().splitlines():
            yield re.sub(r"[\[\]]", "", line)
    for name in ("blind", "validation", "final", "release", "unseen", "extra"):
        for row in json.loads(Path(f"eval/{name}.json").read_text()):
            yield row["text"]


def measure(font, texts, enabled=True):
    start = time.process_time_ns()
    for text in texts:
        shape(font, text, enabled)
    return (time.process_time_ns() - start) / 1e6


def compare(before, after):
    texts = list(examples())
    for text in texts:
        if output(shape(before, text)) != output(shape(after, text)):
            raise AssertionError(text)
    print("Identical glyphs, clusters and positions:", len(texts))
    for label, corpus in {
        "short": ["word", "test", "123"] * 1000,
        "prose": [r["text"] for r in json.loads(Path("eval/unseen.json").read_text())]
        * 5,
        "matches": sorted(set(build.phrases()) | set(build.learned_pairs())),
    }.items():
        samples = [[], [], []]
        for i in range(9):
            for j in [0, 1, 2] if i % 2 else [2, 1, 0]:
                samples[j].append(measure([before, after, before][j], corpus, j != 2))
        a, b, off = map(statistics.median, samples)
        print(
            f"{label} ({len(corpus)} runs): {a:.2f} -> {b:.2f} ms ({a / b:.2f}x), calt off {off:.2f} ms"
        )


if __name__ == "__main__":
    compare(*(hb.Font(hb.Face(Path(p).read_bytes())) for p in sys.argv[1:]))
