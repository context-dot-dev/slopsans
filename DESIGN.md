# Slop Sans

[Try the offline editor](dist/index.html) · [Inspect the evaluation](eval/report.html)

Open index.html in Chrome and select Tech for a longer example. The TTF is installable. Serve the WOFF2 for web use with normal letter spacing and contextual alternates enabled. Keep OFL.txt and EcoGPT-LICENSE.txt with the font. Keep ThirdPartyNotices.txt with the offline model.

**Passage scorers distilled from [DualDet-v3-9B](https://huggingface.co/ecogpt/dualdet-v3-9b) by [EcoGPT](https://ecogpt.com).** This is an independent project.

## What the font does

- OpenType contextual alternates (GSUB calt) underline English clichés as you type. The compiler expands curated templates, mines phrases from paired corpora and fits a small Naive Bayes model to labeled word pairs. COLR paints the red lines with a monochrome fallback. No script is needed for highlighting.
- Stylistic set 3 (GPOS ss03) computes the default document score. Each matching character sequence changes the advance width by a learned integer weight. The editor preprocesses up to 160 words, measures a hidden copy with ss03 off and on, and compares the difference to the calibrated cutoff. This runs locally. The offline editor also offers a probability model via ss01 and a conservative model via ss02. Leave all three sets off in visible text. Other editors would need to implement the same measurement to display a passage result.
- Font + local classifier combines the ss01 and ss02 widths and the cleaned character and word counts using 55 small trees in combined.js. The trees were fitted on the calibration split.
- MiniLM runs separately in the offline editor. Selecting it loads a 44 MiB local bundle containing the model, tokenizer and ONNX Runtime Web. It never changes the underlines.
- The UI requests 45 or more words. It checks only the first 160. Shorter passages still get highlights. A flag is a style cue, never proof of authorship. The score can disagree with the underlines.
- Chrome on macOS was tested. Other apps can disable substitutions or split shaping runs at line wraps or formatting changes. Inter Regular supplies the outlines. The build keeps Inter’s kerning and mark anchors for plain and underlined letters. It uses a double-storey a, barred I, turned l and open 4, with redrawn punctuation and softened dots. The base face is Inter. No Geist outlines are bundled. GSUB substitutions handle highlighting and GPOS positions both versions of each glyph. [David Jones’s kerning article](https://home.octetfont.com/blog/kerning-hard.html) describes a different solution for striped type with a related constraint on spacing.

## Evidence

At a 1% human false-positive budget, Slop Sans caught 443 of 485 machine continuations on the filtered reserve against 164 for EcoGPT. On the six development sources the difference from EcoGPT was 1.8 percentage points with a paired 95% interval from −11.1 to +8.4 points. The editor’s fixed cutoff caught 423 of 485 and flagged three human passages on the reserve.

The [report](eval/report.html) compares 1,850 human and 1,850 machine-written passages. The reference score is one minus the human origin probability. For the 1% comparison, the evaluator sets a separate cutoff for each model on the same human examples, with ties excluded. Each row is recalibrated, including the pooled row. These cutoffs measure ranking at a fixed false-positive budget. They differ from the editor’s fixed cutoff, which was set on development data. The historical counts in [score.json](eval/score.json) use the ss01 cutoff and 0.5 for EcoGPT. Five pairs were dropped from both sides because a normalized scientific text repeated training or calibration data. Two short abstracts were scored directly below the UI length minimum.

The four earlier phrase sets and the file named `unseen.json` are now development data. Of 440 synthetic examples, eight repeats are excluded from the aggregate. Full coverage rose from 131 to 165 of 215 targets, with 12 partial hits and two false alarms on 217 controls. Full coverage permits overlining. The 112 exact cases check both boundaries, character preservation and advances. The separate `extra.json` set still fails its 75% gate with 55 of 100 full matches, 63 overlaps and two false alarms.

## Fitting the passage scorer

We used EcoGPT’s probability for the correct class to weight training examples. A linear SVM first selects 48,000 character sequences using the original pairs and 16,140 pairs of human passages and Qwen3-4B rewrites. A second fit learns integer width adjustments after pruning. In the editor the cutoff is set on 3,712 validation pairs. It does not guarantee a fixed false alarm rate on future writing.

The development comparison includes the original six sources because we inspected those scores during selection. We varied frequency weighting, feature count, supervision strength and the use of paraphrases. A larger generator was also tested. The independent comparison uses one continuation from each of 490 previously reserved HAPE groups, rotating among GPT-4o, GPT-4o mini and Llama 3 70B. It tests new documents from a familiar corpus. We also drop five pairs matching at least 14 consecutive normalized words in training or calibration data. Intervals in [ranking.json](eval/ranking.json) resample pairs 2,000 times with each model’s cutoff re-estimated per draw. They do not account for model selection.

## Training and evaluation data

We scored 119,144 training passages and 7,424 validation passages with DualDet-v3-9B using BF16 on Modal H100s. Group splits and normalized-text deduplication exclude the evaluation passages. The ss01 classifier fits a linear regressor to soft probabilities or clipped logits, prunes character sequences of lengths one through six, refits and quantizes to integer weights. We chose the 30,000-feature probability model by validation agreement minus 0.3 times mean absolute error. An affine calibration supplies the cutoff and score temperature. The input keeps case and replaces runs of digits with a zero.

We also fine-tuned [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) for three epochs on the same soft labels. The second checkpoint won on the same validation criterion. It uses at most 320 WordPiece tokens. The offline export quantizes matrix rows to int8 and computes in float32. The GPU evaluation uses the unquantized checkpoint. We inspected earlier benchmark runs during development. The comparison uses withheld texts and is exploratory. Training overlap for the third-party reference is unknown.

- [HC3, Guo et al.](https://huggingface.co/datasets/Hello-SimpleAI/HC3) supplied human and ChatGPT answers. The split uses normalized question hashes, with 500 pairs each for evaluation and calibration.
- [MAGE, Li et al.](https://huggingface.co/datasets/yaful/MAGE/blob/main/README.md) supplied multi-genre training and validation examples and a separate GPT-4 test across news, dialogue, reviews and medical abstracts.
- [Human–AI Parallel Corpus](https://huggingface.co/datasets/browndw/human-ai-parallel-corpus/blob/main/README.md) supplied parallel continuations. Source documents stay together.
- [ChatGPT Research Abstracts, Nicolai Sivesind](https://huggingface.co/datasets/NicolaiSivesind/ChatGPT-Research-Abstracts/blob/main/README.md) supplied real and generated abstracts for training and calibration.
- [COAI](https://huggingface.co/datasets/coai/ai-text-detection-benchmark) supplied the scientific abstract comparison. The classes are balanced, with no claim that adjacent rows cover the same topic.

## Reproduce

Use Python 3.12, uv and Google Chrome. The normal build uses saved weights and needs no GPU.

```sh
uv venv --python 3.12
uv pip install -r requirements.txt
source .venv/bin/activate
mkdir -p .cache
python build.py
python eval/browser.py
python eval/typography.py
python eval/typography.py dist/SlopSans.woff2
for setname in blind validation final release unseen extra
do
  python eval/check.py dist/SlopSans.ttf --"$setname"
done
python build.py --monochrome --out-dir .cache/monochrome
python eval/monochrome.py
```

For the full comparison, the corpus scripts download pinned benchmark inputs. Saved EcoGPT probabilities are checked against the ordered input hashes. The score check compares Python, TTF in HarfBuzz, and WOFF2 in Chrome.

```sh
python training/corpus.py
python training/transfer.py
python training/supervision.py
python training/reserve.py
python eval/ranking.py
python eval/score.py
python eval/neural.py
python eval/fidelity.py  # exits nonzero below the 99% agreement target
python eval/report.py
```

Saved teacher probabilities in training/ecogpt-probabilities.json are tied to the ordered training input hash. Refitting the font and combined classifier requires no GPU. Run the corpus scripts first, then use the commands below.

```sh
python training/supervision.py
python training/distill.py
python training/fit_student.py
cp .cache/student.json source/model.json
cp .cache/validation.json eval/distillation.json
python build.py
python training/combine.py
python eval/combined.py
```

To refit the passage scorer after preparing the training matrices, run the following. The generation step uses paid Modal GPUs and public training data. Qwen3 rewrites may vary between machines. The saved weights are the reference for exact font builds.

```sh
uvx modal run training/paraphrase.py
python training/refit.py
cp .cache/rank.json source/rank.json
python build.py
python eval/ranking.py
```

To repeat GPU training, use an authorized Modal workspace. These commands upload public corpus passages to Modal and incur GPU and volume charges. The reference download uses a volume named slop-sans-models. Remove that volume once the model and scores are safely downloaded if it was created for this run. Local training needs several GB of RAM. The demo never calls Modal.

```sh
uvx modal run training/teacher.py --download
uvx modal run training/teacher.py --distill  # optional refresh of saved probabilities

uvx modal run training/neural.py --stage prepare
uvx modal run training/neural.py --stage train
uvx modal run training/neural.py --stage evaluate
mkdir -p .cache/neural
uvx modal volume get slop-sans-models student/model.safetensors .cache/neural/model.safetensors
npm install --ignore-scripts --prefix .cache/web onnxruntime-web@1.17.3
python training/export_neural.py
python training/package_neural.py
```

To regenerate the reference evaluation scores while the volume exists, run `uvx modal run training/teacher.py` and then repeat with `--transfer` and `--reserve`. Run the full comparison again after any rebuild.
