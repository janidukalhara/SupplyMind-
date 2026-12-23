# Model card and reproducibility guide

## Forecast target

The operational model predicts the next seven **normalised observed sales** values of a store-product pair. It consumes 28 consecutive days ending on the origin. It is a pooled LightGBM regression model with 145 trees, 48 leaves, learning rate 0.065, L1 objective and seed 42. The fit uses CPU threads and no paid inference service. The same native LightGBM model generates replay values and FastAPI results.

The 19 inputs are the latest value, 3/7/14/28-day rolling means, 28-day standard deviation, corresponding value last week and the mean of the last four matching weekdays for each of sales and outage hours. Peak sales over the last seven days, forecast weekday and lead day complete the set. No future inventory status, actual weather or future sales enter the feature matrix.

## Source and checks

See [attribution](../NOTICE.md) and [pinned digests](../ml/download.py). The original files contain 50,000 series with 90 training days and seven evaluation days each.

| Check | Training | Evaluation |
|---|---:|---:|
| Rows | 4,500,000 | 350,000 |
| Zero-sales rows retained | 200,760 | 14,563 |
| Rows with recorded stockouts during 06–22 | 1,992,006 | 143,438 |
| Top-level null values | 0 | 0 |
| Hourly sales sum mismatches | 0 | 0 |
| Outage count mismatches | 0 | 0 |

The loader verifies SHA-256 digests, key uniqueness, consecutive dates, 24-hour array lengths, stock flags, finite nonnegative targets and aligned evaluation IDs. Hourly mismatches are counted in the frozen reports. These checks cannot verify real customer intent, physical inventory or whether a stockout caused a missed sale. Preserve zero demand and historical outage indicators.

## Selection and uncertainty

1. The 100-series experiment pools three 7-day validation windows with origins on days 69, 76 and 83. Its 2,100 predictions yielded 41.24% WAPE for seasonal naive, 35.25% for LightGBM and 35.22% for XGBoost. XGBoost won this small-sample comparison.
2. The recovery experiment masks 2, 4 and 6-hour blocks on available days and uses earlier observations at the same hour. The mean estimator reduced masked-block MAE from 0.2634 to 0.1597 compared with imputing zero. This is a proxy test. True lost sales during outages have no labels.
3. Eight XGBoost trials cross four parameter choices with original or recovered inputs. The validation winner used recovered features, depth 5, learning rate 0.08 and 90 rounds. Its 34.87% validation WAPE became 32.98% on the original 700 evaluation rows. The original XGBoost achieved 32.37% on those rows. Recovery did not improve overall held-out error, so the recovered challenger remains available for study.
4. The global experiment uses every pair. Seven earlier weekly origins train a validation model, which forecasts days 84–90. Validation WAPE is 34.56%. The 80th percentile of absolute errors at each horizon supplies an empirical radius. The final fit uses origins 34, 41, 48, 55, 62, 69, 76 and 83. This gives 2.8 million horizon-specific labelled examples. Predictions and their digest are saved before the independent scoring command reads evaluation labels.
5. The global LightGBM model uses historical outage features directly. On the same original 700 rows, it achieved 31.76% WAPE. Earlier models were trained on the smaller cohort, so this difference cannot isolate the effect of model family.

## Evaluation from 26 June through 2 July 2024

| Cohort | Forecasts | Seasonal WAPE | Global WAPE |
|---|---:|---:|---:|
| All | 350,000 | 41.8314% | 33.5089% |
| Excluding the earlier 100 pairs | 349,300 | 41.8329% | 33.5127% |
| Days without recorded outages | 206,562 | 38.9090% | 29.8664% |

WAPE is 100 × sum of absolute errors divided by sum of observed sales. The reduction is 8.32 percentage points or 19.90% relative. It is an error metric. Subtracting WAPE from 100 would misrepresent prediction accuracy. The global MAE was 0.3998, RMSE was 0.6822 and signed bias was −0.0305 in the source scale. The nominal 80% bands covered 81.14% overall. Coverage varies across series and horizons. Calibration and the holdout each span one week. Further tuning requires a new holdout.

Native TreeSHAP contributions sum to the raw regression output. The service clips negative forecasts to zero. The dashboard displays the five strongest contributions and the base, in normalised units. The full response includes all 19 contributions and the base as the last value. An association in a tree path is not evidence of causation.

## Reproduce on Windows

Use 64-bit Python 3.12 in PowerShell at the repository root. For the small experiments, use the included reference files. The output directories must be new on repeated runs.

```powershell
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --upgrade pip
& $py -m pip install -r requirements.txt
& $py ml/prepare.py --offline --out ml/prepared/local-01
& $py ml/explore.py ml/prepared/local-01
& $py week2/train.py --data ml/prepared/local-01 --out ml/runs/week2-01
& $py week2/verify.py ml/runs/week2-01
& $py week3/experiment.py --data ml/prepared/reference --out ml/runs/week3-01
```

For the complete data, extract SupplyMind_Data.zip at the root so that ml/data/train.parquet and ml/data/eval.parquet are present. The archive also contains locked.npz, the predictions from the supplied global fit. Alternatively, run the downloader and fit command. The downloader verifies already present files.

```powershell
& $py ml/download.py
& $py week3/evaluate.py --run ml/runs/week3-01
& $py week3/track.py
.\.venv\Scripts\mlflow.exe server --backend-store-uri sqlite:///week3/tracking/mlflow.db --host 127.0.0.1 --port 5000 --workers 1
```

Open [MLflow](http://127.0.0.1:5000). The default import records the eight frozen trials, one final evaluation and the global model. Use `--run ml/runs/week3-01` to log a new bundle. Stop MLflow with Ctrl+C before the full fit on a low-memory laptop.

**Full retraining replaces the local model, predictions, metrics and both seed files.** Work in a fresh clone or branch. Keep the original evaluation intact for comparison. If you have locked.npz from the optional data archive, you can run the score command alone against the matching supplied fit.

```powershell
& $py ml/global_model.py fit
& $py ml/global_model.py score
& $py ml/seed.py
& $py tests/test_global.py
& $py week3/track.py
```

Rebuild the API and web containers after regeneration. Existing PostgreSQL lots remain unchanged. Use a separate fresh database for a different scenario. Weights and binary hashes can vary across numerical libraries or platforms. Compare measured forecasts and regenerate matching artifacts together.

## Review the evidence

- [Data exploration](../ml/prepared/reference/explore.html) and [audit](../ml/prepared/reference/audit.json)
- [Baseline results](../week2/results/leaderboard.csv) and [model report](../week2/results/report.html)
- [Recovery estimates](../week3/reference/recovery.csv), [masking experiment](../week3/reference/mask_scores.csv) and [eight tuning trials](../week3/reference/trials.csv)
- [Feature contributions](../week3/reference/shap_global.csv) and [holdout slices](../week3/reference/final/scores.csv)
- [Frozen training configuration](../models/fit.json) and [global metrics](../models/evaluation.json)
