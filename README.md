# Spot the tumor

**[Play the live demo](https://spot-the-tumor.vercel.app/)** · [Explore the research results](https://spot-the-tumor.vercel.app/#stats)

[EmbeddingGemma Biomed](https://huggingface.co/google/embeddinggemma-biomed) and [Qdrant](https://github.com/qdrant/qdrant) classified **1,879 of 2,048 tissue patches correctly** using a vote among the 11 closest training examples. Finding a tumor somewhere on a slide was harder. Play four rounds against Qbot, then inspect predictions, missed tissue, and false alarms.

[![Play Spot the tumor on a lymph node slide](spot-the-tumor.jpg)](https://spot-the-tumor.vercel.app/)

## Play locally

All results are precomputed. A fresh checkout needs only Python 3 to serve the static game.

```sh
git clone https://github.com/Dylancouzon/spot-the-tumor.git
cd spot-the-tumor
python3 -m http.server 7855 --bind 127.0.0.1 --directory hunt
```

Open [the game](http://127.0.0.1:7855). Tap the tumor to submit a guess. The game scores both pins against the CAMELYON17 outline and advances after 1.65 seconds. Pause to inspect a result. After round four, the page scrolls to the research figures. Select the accuracy ring to jump there anytime. Run `python3 package_game.py` to generate a standalone HTML file in game-dist and a static ZIP. Neither command requires model access or Qdrant.

## Three different questions

1. **Where is the tumor?** The game uses four deliberately selected positive slides. Qbot uses eight annotated 192 × 192 crops from a separate slide (092/1) as the query. We average the 121 visual token states per crop across the eight examples. Qdrant searches 115,313 token vectors from 953 tissue patches by exact cosine similarity. [Grouping](https://qdrant.tech/documentation/search/search/#grouping-api) by slide ID returns one pin per slide. The payload key is called patient because the challenge calls its artificial groupings patients. We use one slide per group. Pins mark token cell centers. Qbot hits three times. That score is a game outcome.
2. **Does this small patch contain tumor cells?** The [PatchCamelyon task](https://github.com/basveeling/pcam) labels a 96 × 96 image by the central 32 × 32 pixels. Our 11-neighbor vote got 1,879 of 2,048 right. A regularized linear classifier got 1,878 right. The one-patch difference gives no basis for preferring either method on accuracy. Neighbors make the references available for inspection.
3. **Is there tumor tissue somewhere on this slide?** This requires finding informative tissue and aggregating evidence. At the default cutoff, the higher-resolution classifier got 366 of 500 decisions right but missed 105 of the 182 positives. A negative node does not imply a cancer-free individual.

These exploratory experiments use public training or benchmark data. [Google lists CAMELYON16/17 and PatchCamelyon among the model's training sources](https://huggingface.co/google/embeddinggemma-biomed). Results cannot establish clinical performance or independence from pretraining.

## Patch experiment

We used a deterministic balanced sample (seed 20261218, first Parquet shard per split, [dataset revision](https://huggingface.co/datasets/1aurent/PatchCamelyon/tree/e4bd149e7a868a9d811fdd9f9a9fb78c05c104ab)). The full PCam training split has 262,144 patches. Our sample has 4,096 training, 1,024 validation, and 2,048 test patches. We checked for identical image bytes across splits and matched hashes of the sampled images, labels, and row indices across machines. This does not rule out visually similar or related samples. The viewer shows all 47 disagreements in dataset row order, with the 11 training neighbors for each query. Scores describe this sample only.

The frozen [Google model](https://huggingface.co/google/embeddinggemma-biomed) at revision a25d1dc4e8aa30d1c18f0dec5562e8fdeb08ef56 ran on Apple M5 Ultra with MPS, half precision, 280 soft-token budget, and normalized 768-dimensional embeddings. No label was passed to the encoder. We chose k by validation balanced accuracy over 1, 3, 5, 7, 11, 15, 21, and 31. Qdrant searched only training vectors, using exact cosine similarity. A strict majority votes positive. The comparator uses training-only standardization and logistic regression, with alpha selected on validation from 1, 10, 100, 1000, and 10000. We used the validation-selected models without refitting. The test classes each have 1,024 patches, so accuracy equals balanced accuracy. Qdrant yielded 880 true positives, 999 true negatives, 25 false alarms, and 144 misses. The approximate sampling context for the included exact binomial intervals is independent patch trials. They do not account for source-slide clustering. Google's reported 90.89% linear probe result uses a separate evaluation. Comparing the numbers cannot establish a win over Google.

The five-method comparison includes a single nearest neighbor, nearest cosine class mean, and a logistic regression on 16 intensity bins per RGB channel. All five models used the same splits. We resampled test patches 5,000 times within label, using identical draws across methods and fixed predictions. The 11-neighbor vote correctly classified 24 of the 47 disagreements and the linear probe correctly classified 23. The paired difference was +0.05 percentage points (95% percentile interval −0.63 to +0.68). These intervals omit training uncertainty and correlation among patches from the same slide.

## Whole-slide experiment

[CAMELYON17](https://camelyon17.grand-challenge.org/Data/) is provided by Radboud University Medical Center, CC0. We used all 500 slides in the public [stage table](https://camelyon-dataset.s3.us-west-2.amazonaws.com/CAMELYON17/stages.csv). We treat macro (87), micro (59), and isolated tumor cells (36) as positive for tumor cells. The remaining 318 slides are negative. The organizers [constructed artificial patient IDs](https://camelyon17.grand-challenge.org/Evaluation/). We hold out one entire center at a time. The four game slides and example slide remain part of this cohort. We did not use their outlines for fitting.

The original six-view method crops stained tissue on level 6 and splits it into a 3 × 2 grid. The new method uses level 6 only to locate tissue. It selects 24 nonoverlapping fields on level 4 (approximately 1/16 linear resolution) with a density-weighted farthest-point heuristic. A 384 × 384 field covers about 6,144 × 6,144 source pixels. We checked 144 sampled crops against independently decoded level-4 images on six slides. Both use a 140 soft-token budget. The original used float32 and the new run float16. We changed resolution, spatial selection, number of fields, and precision together. The results do not isolate the effect of resolution.

For each held-out center, inner cross-validation across the other four centers selects the pooling rule and regularization strength by mean ROC AUC. Candidate features are the mean, maximum, standard deviation, mean with maximum, and mean with standard deviation. We standardize each feature using the training centers and fit class-balanced logistic regression. Qdrant ranks each held-out center by exact dot product with the fitted weights. We add the intercept and flag nonnegative scores. Scores are uncalibrated. The query timer covers the Python client call for 100 pre-encoded slides, with one warm-up and 20 timed calls per center. It excludes all preprocessing and inference.

| Run | TP | FN | TN | FP | Accuracy | ROC AUC |
|---|---:|---:|---:|---:|---:|---:|
| Initial mean and maximum | 75 | 107 | 215 | 103 | 58.0% | 0.5818 |
| Six views, nested selection | 124 | 58 | 183 | 135 | 61.4% | 0.6635 |
| 24 fields, nested selection | 77 | 105 | 289 | 29 | 73.2% | 0.6725 |

The higher-resolution run traded sensitivity for specificity. Its ROC AUC improvement of 0.009 has a paired 95% interval of roughly −0.050 to +0.064. We drew 2,000 bootstrap samples of slides within center and label, conditional on the fitted models. These intervals exclude retraining and new-center uncertainty. We reused this cohort during development. Always predicting negative yields 63.6% accuracy. At default, the 24-field model flags 62/87 macro, 11/59 micro, and 4/36 isolated-cell slides.

The separate sampling audit uses the 50 available outlines only after field selection. We rasterize the annotations minus exclusions at level 4 and count any intersecting tumor pixel. The first six of the 24 fields reached a tumor in 20 slides. The full 24 reached 42. The fitted classifier flagged only 15 of those 42. The other eight slides included four micro and four isolated-cell cases. The audit is a geometry check. Its first six fields are different from the original six-view grid.

## Reproduce from this directory

Use Python 3.12, Docker, uv, and an account with access to the gated Google model. The scripts create local collections and write into raw/. Use an empty project folder for a fresh experiment. Cached arrays should be regenerated if inputs change. Leave QDRANT_URL and QDRANT_API_KEY unset for local use. Benchmark scripts connect to localhost:6358. Stop the static preview before running the optional development server on the same port.

```sh
uv venv .venv --python 3.12
source .venv/bin/activate
uv pip install -r requirements.txt
hf auth login
docker run -d --name biolens-search -p 127.0.0.1:6358:6333 qdrant/qdrant:v1.20.3
python catalog.py
python acquire.py
python patients.py
python dense.py
python spatial.py
python slides.py
python verify_hunt.py
python game_bench.py
python cohort.py
python cohort_encode.py
python detection.py
python hires.py
python high_encode.py
python detection.py --high
python sample_audit.py
python verify_detection.py
python evidence.py
python pcam.py download
python pcam.py
python probe.py
python patch_check.py
python compare.py
python package_game.py
uvicorn game_server:app --port 7855 --no-access-log
```

Use Chrome and python playtest.py to test the server, standalone file, and static site. The development server retains /pick for checking the live grouped query. The interface reads verified picks from fields/picks.json. Only game-web is intended for static hosting. Provide a public origin to package_game.py to generate absolute preview URLs. To record the vertical clip, install FFmpeg, run `playwright install ffmpeg`, and run `python capture.py` with the preview running. The video uses four scripted player guesses and real saved results.

The research files in hunt/fields include patch.json (first-shard row IDs, scores, training neighbor IDs, and votes), comparison.json (five sets of predictions, paired intervals, and all disagreements), audit.json (sample coordinates and outline geometry), hires.json, detection.json, baseline.json (out-of-fold predictions), evidence.json (ROC curves and intervals), and bench.json (game timings). Precomputed figures and labels are included so readers can inspect results without running the models.
