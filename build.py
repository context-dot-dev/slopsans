import argparse
import json
import re
import shutil
from collections import Counter
from itertools import product
from math import log
from pathlib import Path
from string import ascii_lowercase

from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.otlLib.builder import buildCoverage, buildLookup
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot

from typography import design, restore_layout
from positioning import compile_score

source = Path("source")
out = Path("dist")


def learned_pairs():
    # Two categorical features, with add-one smoothing and equal class priors.
    for block in (source / "training.txt").read_text().strip().split("\n\n"):
        labels, left, right = zip(*(line.split() for line in block.splitlines()))

        def weights(values, labels=labels):
            counts = Counter(zip(labels, values))
            size = len(set(values))

            def probability(label, token):
                return (counts[label, token] + 1) / (labels.count(label) + size)

            return {v: log(probability("+", v) / probability("-", v)) for v in values}

        for (a, x), (b, y) in product(weights(left).items(), weights(right).items()):
            if x + y >= 1.1:
                yield a + " " + b


def phrases():
    yield from (source / "mined.txt").read_text().splitlines()
    yield from (source / "cues.txt").read_text().splitlines()
    for line in (source / "phrases.txt").read_text().splitlines():
        parts = re.split(r"[{}]", line)
        for combination in product(*(p.split("|") for p in parts)):
            yield "".join(combination)


def set_names(font, monochrome=False):
    names = font["name"]
    names.names = [n for n in names.names if n.nameID in (0, 13, 14)]
    family = "Slop Sans Monochrome" if monochrome else "Slop Sans"
    postscript = "SlopSansMonochrome-Regular" if monochrome else "SlopSans-Regular"
    for i, value in {
        1: family,
        2: "Regular",
        3: f"{family} Regular 3.100",
        4: f"{family} Regular",
        5: "Version 3.100",
        6: postscript,
        10: "Passage scorer distilled from DualDet-v3-9B by EcoGPT https://ecogpt.com https://huggingface.co/ecogpt/dualdet-v3-9b",
    }.items():
        names.setName(value, i, 3, 1, 0x409)


def underlines(font, glyphs, color=True):
    glyf = font["glyf"]
    # Use foreground layers for both states so Chrome rasterizes them at the same weight.
    layers = (
        {
            g: [(g, 0xFFFF)]
            for g in set(font.getBestCmap().values())
            if glyf[g].numberOfContours
        }
        if color
        else None
    )
    for name in sorted(glyphs):
        width, bearing = font["hmtx"][name]
        pen = TTGlyphPen(None)
        # Complete cycles meet at the same height and slope across glyph boundaries.
        cycles = max(1, round(width / 590))
        quarter = width / (cycles * 4)
        amplitude = round(quarter * 0.45)
        pen.moveTo((0, -552))
        for start, direction, center in [(0, 1, -552), (width, -1, -459)]:
            if direction < 0:
                pen.lineTo((width, center))
            for i in range(2 * cycles):
                x = start + direction * 2 * i * quarter
                y = center + direction * (-1) ** i * amplitude
                pen.qCurveTo(
                    (round(x + direction * quarter), center + 2 * (y - center)),
                    (round(x + direction * 2 * quarter), center),
                )
        pen.closePath()
        rule = name + ".line"
        flag = name + ".flag"
        glyf[rule] = pen.glyph()
        font["hmtx"][rule] = width, 0
        pen = TTGlyphPen(glyf)
        if color:
            layers[flag] = []
        if name != "space":
            pen.addComponent(name, (1, 0, 0, 1, 0, 0))
            if color:
                layers[flag].append((name, 0xFFFF))
        pen.addComponent(rule, (1, 0, 0, 1, 0, 0))
        glyf[flag] = pen.glyph()
        font["hmtx"][flag] = width, min(0, bearing)
        if color:
            layers[flag].append((rule, 0))
    if color:
        font["COLR"] = buildCOLR(layers, version=0)
        font["CPAL"] = buildCPAL([[(0.98, 0.17, 0.25, 1.0)]])


def record(index, lookup=0):
    action = ot.SubstLookupRecord()
    action.SequenceIndex = index
    action.LookupListIndex = lookup
    return action


def rule(seq, before=False, after=False):
    r = ot.ChainSubClassRule()
    r.Backtrack = [1] if before else []
    r.Input = seq[1:]
    r.LookAhead = [1] if after else []
    r.SubstLookupRecord = (
        [] if before or after else [record(i) for i in range(len(seq))]
    )
    return r


def single(mapping):
    sub = ot.SingleSubst()
    sub.mapping = mapping
    return buildLookup([sub], table="GSUB")


def tag_letters(font, glyphs, suffix):
    tags = {}
    for g in sorted(glyphs):
        alias = f"{g}.start{suffix}"
        font["glyf"][alias] = font["glyf"][g]
        font["hmtx"][alias] = font["hmtx"][g]
        tags[g] = alias
    return tags


def classes(groups):
    result = ot.ClassDef()
    result.classDefs = {
        g: i for i, names in enumerate(groups.values(), 1) for g in names
    }
    return result


def context(font, groups, letters, coverage):
    table = ot.ChainContextSubst()
    table.Format = 2
    table.InputClassDef = classes(groups)
    table.BacktrackClassDef = ot.ClassDef()
    table.BacktrackClassDef.classDefs = {g: 1 for g in letters}
    table.Coverage = buildCoverage(coverage, font.getReverseGlyphMap())
    table.ChainSubClassSet = [None] * (len(groups) + 1)
    return table


def candidates(font, groups, letters, prefixes, lookups=None):
    # Only the first letter is input. Consuming the prefix would hide overlaps.
    # Split the large dictionary index by initial pair to bound linear scans.
    if lookups is not None:
        branches = {}
        for prefix, lookup in prefixes.items():
            branches.setdefault(prefix[:2], {})[prefix] = lookup
        prefixes = {}
        for key, branch in branches.items():
            prefixes[key] = len(lookups)
            lookups.append(candidates(font, groups, letters, branch))
    codes = {c: i + 1 for i, c in enumerate(groups)}
    table = context(
        font, groups, letters, {g for prefix in prefixes for g in groups[prefix[0]]}
    )
    table.LookAheadClassDef = table.InputClassDef
    for prefix, lookup in sorted(prefixes.items()):
        first = codes[prefix[0]]
        if not table.ChainSubClassSet[first]:
            group = ot.ChainSubClassSet()
            group.ChainSubClassRule = [rule([first], before=True)]
            table.ChainSubClassSet[first] = group
        r = rule([first])
        r.LookAhead = [codes[c] for c in prefix[1:]]
        r.SubstLookupRecord = [record(0, lookup)]
        table.ChainSubClassSet[first].ChainSubClassRule.append(r)
    return buildLookup([table], table="GSUB", extension=True)


def batches(words):
    # A phrase and all its extensions must share a bucket for longest-first
    # matching. Stop at a terminal even if the prefix would otherwise be longer.
    buckets = {}
    for word in sorted(words):
        prefix = next((word[:n] for n in range(1, 10) if word[:n] in words), word[:10])
        buckets.setdefault(prefix, []).append(word)
    batch = {}
    size = 0
    for prefix, entries in buckets.items():
        if size and size + len(entries) > 64:
            yield batch
            batch, size = {}, 0
        batch[prefix] = entries
        size += len(entries)
    yield batch


def dictionary(font, groups, words, letters, lookups):
    # A temporary start glyph selects just the subtables for its prefix.
    # Inside phrases and at word boundaries it still counts as the same letter.
    codes = {c: i + 1 for i, c in enumerate(groups)}
    marked = {c: list(names) for c, names in groups.items()}
    prefixes, restore, tables = {}, {}, []
    for i, batch in enumerate(batches(words)):
        initials = sorted({s[0] for s in batch})
        tag = tag_letters(font, [g for c in initials for g in groups[c]], i)
        for c in initials:
            marked[c].extend(tag[g] for g in groups[c])
        restore.update({alias: g for g, alias in tag.items()})
        prefixes.update(dict.fromkeys(batch, len(lookups)))
        lookups.append(single(tag))
        entries = sorted(
            (w for bucket in batch.values() for w in bucket), key=lambda w: (-len(w), w)
        )
        for start in range(0, len(entries), 95):
            tables.append((list(tag.values()), entries[start : start + 95]))

    font.getReverseGlyphMap(rebuild=True)
    paint = lookups[0].SubTable[0].mapping
    paint.update({alias: paint[g] for alias, g in restore.items()})
    boundary = letters | set(restore)

    def table(coverage, entries):
        t = context(font, marked, boundary, coverage)
        t.LookAheadClassDef = t.BacktrackClassDef
        for word in entries:
            seq = [codes[c] for c in word]
            if not t.ChainSubClassSet[seq[0]]:
                group = ot.ChainSubClassSet()
                group.ChainSubClassRule = []
                t.ChainSubClassSet[seq[0]] = group
            rules = t.ChainSubClassSet[seq[0]].ChainSubClassRule
            rules.extend([rule(seq, after=True), rule(seq)])
        return t

    return [
        candidates(font, groups, boundary, prefixes, lookups),
        buildLookup([table(*args) for args in tables], table="GSUB", extension=True),
        single(restore),
    ]


CUES = [
    "here's the thing",
    "the best part?",
    "the best part",
    "read that again",
    "buckle up",
    "let's dive in",
    "the good news",
    "the bad news",
    "let that sink in",
    "here's the catch",
    "the bottom line",
    "the key takeaway",
    "the takeaway",
    "think again",
    "picture this",
    "imagine this",
    "full stop",
]


def contrasts():
    for prefix, suffix in [
        ("it's", "it's"),
        ("it is", "it is"),
        ("is", "it is"),
        ("it's", "it is"),
        ("it is", "it's"),
        ("is", "it's"),
    ]:
        for sep in [", ", ". ", " — "]:
            for length in range(1, 33):
                yield prefix + " not just ", length, sep + suffix
    for prefix, suffix in [
        ("you don't need more ", ", you need"),
        ("that's where ", " comes into play"),
        ("this is where ", " comes into play"),
        ("where ", " comes into play"),
        ("stop ", ", start"),
        ("stop ", " and start"),
        ("it's not about ", ", it's about"),
        ("it's not about ", ". it's about"),
        ("this isn't ", ", it's"),
        ("it's not ", ", it's"),
        ("it's not ", ". it's"),
    ]:
        for length in range(2, 29):
            yield prefix, length, suffix


def features(groups, letters, tags):
    names = sorted(set().union(*groups.values()))

    def fmt(chars):
        return " ".join("@c" + str(list(groups).index(c)) for c in chars)

    yield "languagesystem DFLT dflt; languagesystem latn dflt;"
    yield "feature ss01 { pos space 1; } ss01;"
    yield "feature ss02 { pos space 2; } ss02;"
    yield "feature ss03 { pos space 3; } ss03;"
    for i, group in enumerate(groups.values()):
        if group[0] in tags:
            yield f"@start{i} = [{' '.join(tags[g] for g in group)}];"
            group = group + [tags[g] for g in group]
        yield f"@c{i} = [{' '.join(group)}];"
    yield "@word = [" + " ".join(sorted(letters | set(tags.values()))) + "];"
    yield "@gap = [@word space hyphen quotesingle quoteright];"
    yield (
        "lookup Paint { sub ["
        + " ".join(names)
        + "] by ["
        + " ".join(n + ".flag" for n in names)
        + "]; } Paint;"
    )
    yield "feature calt { lookup Contrast useExtension {"

    def guard(phrase, suffix):
        first, rest = fmt(phrase).split(" ", 1)
        first = first.replace("@c", "@start")
        return f"ignore sub {first}' {rest} {suffix};"

    for cue in CUES:
        if cue[-1].isalpha():
            yield guard(cue, fmt(" ") + " @word")

    def mark(pattern):
        tokens = pattern.split()
        tokens[0] = tokens[0].replace("@c", "@start")
        yield "ignore sub " + " ".join(t + "'" for t in tokens) + " @word;"
        yield "sub " + " ".join(t + "' lookup Paint" for t in tokens) + ";"

    for cue in CUES:
        yield from mark(fmt(cue))
    for prefix, length, suffix in contrasts():
        yield from mark(fmt(prefix) + " " + "@gap " * length + fmt(suffix))
    yield "} Contrast; } calt;"
    yield "@run = [" + " ".join(names) + "];"
    yield "feature calt { lookup KeepContext { sub @run @run' by @run; } KeepContext; } calt;"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build Slop Sans font files.")
    parser.add_argument(
        "--monochrome",
        action="store_true",
        help="Omit COLR/CPAL tables so glyphs and underlines inherit the text color.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=out,
        help="Directory for built font files (default: dist).",
    )
    args = parser.parse_args(argv)
    target = args.out_dir
    target.mkdir(parents=True, exist_ok=True)
    font = TTFont(source / "inter-regular.ttf", recalcTimestamp=False)
    design(font)
    original, gdef = font["GPOS"], font["GDEF"]
    for tag in ("GSUB", "GPOS", "STAT"):
        del font[tag]
    set_names(font, monochrome=args.monochrome)
    cmap = font.getBestCmap()
    groups = {
        c: sorted({cmap[ord(v)] for v in variants})
        for c, variants in [(c, c + c.upper()) for c in ascii_lowercase]
        + [(c, c) for c in " ,.-?!—:0123456789"]
        + [("'", "'’")]
    }
    letters = {g for c in ascii_lowercase for g in groups[c]}
    underlines(font, set().union(*groups.values()), color=not args.monochrome)
    tagged = tag_letters(font, letters, "")
    font.getReverseGlyphMap(rebuild=True)
    addOpenTypeFeaturesFromString(font, "\n".join(features(groups, letters, tagged)))
    gsub = font["GSUB"].table
    learned = set(learned_pairs())
    words = (set(phrases()) | learned) - set(CUES)
    print(len(words), "phrases including", len(learned), "scored pairs")
    lookups = gsub.LookupList.Lookup
    assert lookups[0].LookupType == 1
    # Shapers apply feature lookups in LookupList order. Keep the two nested
    # actions first, then run each prefix test, exact match and cleanup in turn.
    paint, contrast, keep, identity = lookups
    keep.SubTable[0].SubstLookupRecord[0].LookupListIndex = 1
    lookups[:] = [paint, identity]
    mapping = paint.SubTable[0].mapping
    mapping.update({alias: mapping[g] for g, alias in tagged.items()})
    starts = set(CUES) | {prefix for prefix, _, _ in contrasts()}
    prefixes = {s[:8]: len(lookups) for s in starts}
    lookups.append(single(tagged))
    tests = [
        candidates(font, groups, letters | set(tagged.values()), prefixes),
        contrast,
        single({v: k for k, v in tagged.items()}),
    ]
    tests.extend(
        dictionary(
            font, groups, words, letters | {g + ".flag" for g in letters}, lookups
        )
    )
    tests.append(keep)
    gsub.FeatureList.FeatureRecord[0].Feature.LookupListIndex = list(
        range(len(lookups), len(lookups) + len(tests))
    )
    lookups.extend(tests)
    model = json.loads((source / "model.json").read_text())
    rank = json.loads((source / "rank.json").read_text())
    previous = json.loads((source.parent / "training/v2.json").read_text())
    font["GDEF"] = gdef
    restore_layout(font, original)
    compile_score(font, model["weights"], "ss01")
    compile_score(font, previous["weights"], "ss02")
    compile_score(font, rank["weights"], "ss03")
    font["head"].fontRevision = 3.10
    demo = target / "index.html"
    if not args.monochrome and demo.exists():
        html = demo.read_text()
        for key, params in [("font", model), ("conservative", previous), ("rank", rank)]:
            html = re.sub(
                rf"{key}Cutoff = -?\d+", f"{key}Cutoff = {params['threshold']}", html
            )
        demo.write_text(html)
    stem = "SlopSans-Monochrome" if args.monochrome else "SlopSans"
    font.save(target / f"{stem}.ttf")
    font.flavor = "woff2"
    font.save(target / f"{stem}.woff2")
    shutil.copy(source / "Inter-OFL.txt", target / "OFL.txt")


if __name__ == "__main__":
    main()
