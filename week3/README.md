# SupplyMind AI | Week 3 lab

## Decision

Keep Week 2 XGBoost as the default. The stockout-aware candidate won the training-period comparison, but scored 32.98% WAPE against Week 2's 32.37% on the one reserved week. Both beat Seasonal Naive at 41.14%. One test week gives limited evidence. The app exposes both forecasts for comparison. The target is normalised observed sales, not confirmed unmet demand.

This folder is an add-on. It includes a tested reference run and no raw train or evaluation downloads. Keep the Week 1 and Week 2 folders next to it. You may inspect reference/final/scores.csv immediately or reproduce the pipeline below. All commands run in Windows PowerShell at the SupplyMind-AI project root. Code was tested under Linux on Python 3.12.

## 1. Prepare the environment

Copy the extracted week3 folder beside ml and week2. Preserve your earlier scripts and data. These checks identify the files needed to reproduce the exact comparison.

~~~powershell
Test-Path .\ml\run.py
Test-Path .\ml\prepared\reference\audit.json
Test-Path .\week2\results\selected.ubj
Test-Path .\week2\results\next7.csv
Test-Path .\week3\experiment.py
~~~

If the Week 2 results were excluded by Git, restore the original week2/results directory from the previous ZIP. The earlier model, settings and locked predictions are needed. Use a separate environment to protect earlier dependencies. Use py -3.11 instead if that is your installed runtime.

~~~powershell
py -3.12 -m venv .venv-week3
$py = ".\.venv-week3\Scripts\python.exe"
& $py -m pip install -r .\ml\requirements.txt -r .\week2\requirements.txt -r .\week3\requirements.txt
& $py -m pip check
& $py -m unittest discover -s week3 -v
~~~

Select .venv-week3\Scripts\python.exe using Python: Select Interpreter in VS Code. Redefine $py after opening another terminal. Keep .venv-week3/ in the root .gitignore. Never stage the environment. For the original reference on Windows x64, use xgboost-cpu 3.1.3 from Week 2. The native contribution API calculates TreeSHAP without an extra shap or numba package.

## 2. Recover missing demand and run eight trials

~~~powershell
$run = ".\ml\runs\week3-01"
& $py .\week3\experiment.py --data .\ml\prepared\reference --out $run
~~~

You can substitute ml/prepared/my-run if it contains the same 100 pairs and frozen Week 1 splits. No raw data download is needed for training. The script refuses to overwrite old results. If you used another folder name, reuse it in every command. The API and tests can also use the prebuilt reference and skip local retraining entirely.

### How recovery works

Open core.py. estimates groups by store and product and creates one series per hour for 06:00 through 21:59. An unavailable hour never counts as an observed zero for the recovery estimator. Shifting by one day within each group keeps the current and subsequent days out. Three methods are measured on the same independently hidden blocks.

- Zero assumes no sales.
- Median uses at least three earlier available values at the same weekday and hour. It falls back to the prior same-hour median across weekdays.
- Mean averages available sales at that hour over earlier days for the same store-product pair.

On days 29-69, every fully available reporting window supplies one random block of each length (2, 4 and 6 hours). Seed 42 fixes the block positions. All methods are blind to all current-day sales, so masking the selected hours only in the scoring function is sufficient. The three blocks per day can overlap. These are 7,242 tests from 2,414 eligible pair-days, not 7,242 independent days. Score the MAE of block totals. No observed demand exists for actual stockouts. Random block tests may be easier than shortages during demand surges.

~~~powershell
Import-Csv "$run\mask_scores.csv" | Format-Table
Import-Csv "$run\recovery.csv" | Where-Object { [double]$_.extra -gt 0 } | Select-Object -First 5
~~~

hours=0 in the summary means all block lengths combined. The reference MAE is 0.26337 for zero, 0.16170 for median and 0.15970 for mean. The mean wins overall, although median wins the two-hour subset. At unavailable hours we add only max(0, estimate minus observed). With no available past observations, we flag the hour and add nothing. Of 27,410 stockout hours, 985 remained unresolved. The adjustment increased historical sales in 3,795 of 9,000 rows. Keep these as estimates.

### How retraining and tuning work

Open experiment.py. The seven original inputs remain. Recovered candidates add adjusted_last, adjusted_week, adjusted7, adjusted28 and unresolved7. These describe the adjusted current day, prior matching weekday, 7- and 28-day adjusted averages and unresolved hours over seven days. Training labels stay equal to observed sales. No target-day stockout status is used as a predictor.

| Configuration | Max depth | Learning rate | Rounds | Original WAPE | With recovery |
|---|---:|---:|---:|---:|---:|
| 0 | 5 | 0.05 | 140 | 35.219% | 35.024% |
| 1 | 3 | 0.05 | 140 | 35.101% | 34.880% |
| 2 | 5 | 0.08 | 90 | 34.933% | 34.866% |
| 3 | 3 | 0.08 | 90 | 35.183% | 34.906% |

~~~powershell
Import-Csv "$run\trials.csv" | Format-Table trial,depth,eta,rounds,wape_pct,mae,rmse
Import-Csv "$run\folds.csv" | Where-Object trial -eq recovered_2
~~~

Fit each candidate from scratch at days 69, 76 and 83, then forecast the next seven days. The rule is lowest pooled WAPE on 2,100 forecasts, with RMSE then name for ties. Comparing raw_2 to recovered_2 isolates a 0.067 percentage point validation gain from recovery at fixed settings. Comparing raw_0 to recovered_2 also includes tuning. The small differences do not establish a durable improvement.

## 3. Inspect SHAP and uncertainty

~~~powershell
Import-Csv "$run\shap_global.csv" | Select-Object -First 6
Import-Csv "$run\shap_local.csv" | Select-Object -First 1 | Format-List
Get-Content "$run\freeze.json"
~~~

The selected model is refitted on 41,300 examples through 25 June. The code computes exact native TreeSHAP on all 700 forecasts, before evaluating their labels. For each row, base plus the signed feature contributions equals raw_prediction within tolerance. Negative margins are clipped to zero after explanation. Mean absolute contributions rank features across this batch. Correlated features can divide credit. The values do not prove causation.

For store 5, product 41 on 26 June, the reference margin is 0.7405. The base is 1.0361. The seven-day observed mean contributes -0.0950 and the adjusted seven-day mean contributes +0.0621. The other inputs explain the remaining difference.

The Week 3 bands use the 80th percentile of absolute validation errors at each horizon. They are empirical intervals. They share the data used in model selection and do not guarantee future coverage. Model, forecasts and diagnostics are hashed in freeze.json before the evaluation file is used. Keep the generated files unchanged. Use copies if opening and editing CSVs in Excel.

## 4. Log experiments to local MLflow

~~~powershell
& $py .\week3\track.py --run $run
~~~

This imports the eight validation trials with parameters, per-fold WAPE and aggregate metrics. The validation winner's model and reports are attached. Logging runs separately to save memory. The default track.py invocation without --run imports the included reference, which already has final scores. Repeating the command for an unchanged bundle skips finished runs.

## 5. Reproduce final evaluation once

The official comparison has already been performed in the supplied reference. Running it again on your copy is a reproduction, not a new test. Never tune using the answers in the evaluation file. Collect a new time period for any future independent claim.

~~~powershell
Test-Path .\ml\data\eval.parquet
~~~

If missing, use the original Week 1 downloader with & $py .\ml\download.py. It also checks the training download. Then run the following commands.

~~~powershell
& $py .\week3\evaluate.py --run $run
Import-Csv "$run\final\scores.csv" | Where-Object segment -eq all | Format-Table
& $py .\week3\track.py --run $run
~~~

The scoring script verifies the frozen files and official evaluation hash. It joins 700 unique store, product and date keys across 26 June to 2 July 2024. The week column is the seasonal forecast, week2 uses the earlier frozen model and selected is the validation-selected Week 3 candidate. Negative bias means average underprediction.

| Forecast | WAPE | MAE | RMSE | Bias |
|---|---:|---:|---:|---:|
| Seasonal Naive | 41.142% | 0.5385 | 0.8990 | -0.0712 |
| Week 2 | 32.371% | 0.4237 | 0.6711 | -0.0726 |
| Week 3 | 32.982% | 0.4317 | 0.6942 | -0.0802 |

On 289 days with a recorded stockout, Week 3 scored 39.05% WAPE versus 39.26% for Week 2. On the other 411 days it scored 29.31% versus 28.20%. These are errors against observed sales. Week 3's nominal 80% bands covered 540 of 700 observations (77.14%). Keep Week 2 as the existing default. No refit or threshold changes were made using the evaluation labels.

### Inspect the tracking UI

~~~powershell
$env:MLFLOW_SERVER_ENABLE_JOB_EXECUTION = "false"
.\.venv-week3\Scripts\mlflow.exe server --backend-store-uri sqlite:///week3/tracking/mlflow.db --host 127.0.0.1 --port 5000 --workers 1
~~~

Go to http://127.0.0.1:5000 and open SupplyMind-Week3. Filter type=validation to compare candidates, then open final-evaluation separately. The local SQLite database contains machine-specific artifact paths. Rebuild it with track.py on each machine. Stop with Ctrl+C before starting FastAPI on a low-memory laptop.

## 6. Serve both models through FastAPI

~~~powershell
& $py -m uvicorn api:app --app-dir week3 --host 127.0.0.1 --port 8000
~~~

By default this loads the verified reference. To use your own frozen Week 3 candidate, set $env:SUPPLYMIND_RUN = (Resolve-Path $run).Path before starting the server. The Week 2 default still comes from week2/results. Open http://127.0.0.1:8000/docs. In a second PowerShell terminal run the following.

~~~powershell
$base = "http://127.0.0.1:8000"
Invoke-RestMethod "$base/health"
$body = (Invoke-RestMethod "$base/example") | ConvertTo-Json -Depth 8
$old = Invoke-RestMethod "$base/predict" -Method Post -ContentType "application/json" -Body $body
$new = Invoke-RestMethod "$base/predict?model=week3" -Method Post -ContentType "application/json" -Body $body
$old.days | Format-Table date,h,forecast
$new.days | Format-Table date,h,forecast
$new.days[0].shap
~~~

For this example, the first days should be approximately 0.68024 and 0.74051 respectively. Both endpoints return seven forecasts in normalised units. Use stockout=1 for unavailable hours and 0 for available hours. Every day requires 24 hourly sales and 24 flags. Supply 28-90 consecutive dates in ascending order. Provide all 90 for exact replay of the recovery history. Inputs must already use the benchmark scale. This local prototype has no authentication or unit conversion. Keep it on localhost.

## 7. Finish and commit

Tests cover future information leakage, masked sales isolation, recovery bounds, evaluation metrics, API replay, malformed dates and minimum history. To preserve the files used in testing, retain week3/reference. Review all files before staging and observe the source licence.

~~~powershell
git add week3
git status --short
git diff --cached --stat
~~~

If the staged list is correct, use git commit -m "Evaluate stockout-aware XGBoost and serve comparable SHAP forecasts". Do not include environments, raw downloads, tracking databases or secrets.

## Sources

Data and derived observations from [Dingdong-Inc, FreshRetailNet-50K](https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Wang et al., 2025](https://arxiv.org/abs/2505.16319). Changes include sampling, hourly aggregation, imputation, forecasting, explanations and scoring. Retain attribution when sharing. See [XGBoost prediction API](https://xgboost.readthedocs.io/en/stable/python/python_api.html), [MLflow tracking](https://mlflow.org/docs/latest/ml/tracking/quickstart/) and [FastAPI](https://fastapi.tiangolo.com/tutorial/first-steps/).
