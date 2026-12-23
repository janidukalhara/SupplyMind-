# SupplyMind AI | Week 2 model comparison

This is an add-on to the original Week 1 project. Copy the extracted week2 folder into SupplyMind-AI beside ml. Do not overwrite your existing files. Open the project root in VS Code. Commands below use Windows PowerShell. Python 3.12, 64-bit and the Week 1 dependencies are assumed.

## 1. Locate your data

~~~powershell
Test-Path .\week2\train.py
Test-Path .\ml\run.py
Test-Path .\.venv\Scripts\python.exe
Test-Path .\ml\prepared\my-run\audit.json
~~~

The first three checks should return True. If only the last is False, add --data ml/prepared/reference to each train.py command. This uses the same 100 real histories delivered in Week 1. For another prepared folder, supply its path instead. Never use the raw evaluation file as an input.

## 2. Add the two CPU libraries

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r .\week2\requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -c "import lightgbm,xgboost; print(lightgbm.__version__,xgboost.__version__)"
~~~

Expected versions are 4.6.0 and 3.1.3. If you already have the full xgboost distribution installed, use a separate clean virtual environment with both ml/requirements.txt and week2/requirements.txt. Avoid installing xgboost and xgboost-cpu in the same environment since both provide the xgboost module. If a Windows DLL is missing consult the [XGBoost installation guide](https://xgboost.readthedocs.io/en/stable/install.html) for Microsoft's Visual C++ runtime.

## 3. Check the three chronological folds

~~~powershell
.\.venv\Scripts\python.exe .\week2\train.py --check
~~~

The checker verifies the daily file against its manifest, reconstructs features with the Week 1 code, then compares them against each stored training and validation file. It rejects stale data, repeated targets and labels after the cutoff in a fitting set. Do not combine the overlapping training sets.

| Last observed date | Training rows | Forecast dates in 2024 | Validation rows |
|---|---:|---|---:|
| 4 June | 26,600 | 5-11 June | 700 |
| 11 June | 31,500 | 12-18 June | 700 |
| 18 June | 36,400 | 19-25 June | 700 |

## 4. Train and select

~~~powershell
.\.venv\Scripts\python.exe .\week2\train.py
~~~

Read the functions in train.py in this order.

1. check_data loads your prepared rows. The target is actual, the observed sales on the forecast date. IDs and dates identify rows but remain outside the seven predictors.
2. fit and predict implement the three candidates. Seasonal Naive copies week, the observation seven days before the target. It needs no model fitting. Both tree models use last, week, mean7, mean28, oos7, h and weekday. Each uses 140 rounds of absolute-error boosting, learning rate 0.05, depth at most 5, seed 42 and two CPU threads. Feature names and parameters are recorded in selection.json. These are fixed configurations. There is no tuning on validation or official test labels.
3. compare fits both trees afresh at each cutoff, predicts all seven days without updating from validation sales and clips negative predictions to zero. Availability is joined only after forecasting for subgroup evaluation.
4. scores computes MAE (mean absolute error), RMSE (square root of mean squared error), WAPE (100 times total absolute error divided by total actual sales) and signed bias (mean prediction minus actual). WAPE is undefined when the sum of actuals is zero. Unlike row-level percentage error, a zero-sales row still contributes its absolute error to the pooled numerator.
5. select ranks by pooled WAPE across all 2,100 predictions per model. Exact ties prefer smaller RMSE, followed by model order. Pooled MAE and WAPE always have the same ranking on these shared labels. RMSE penalises larger misses more, while bias signals systematic over- or underprediction.
6. refit uses all eligible labels through 25 June. This produces 41,300 labelled training examples for the selected method. The program saves the native model and 700 prospective forecasts for 26 June to 2 July. It reloads the model and checks predictions before publishing the output folder.

## 5. Verify and inspect

~~~powershell
.\.venv\Scripts\python.exe .\week2\verify.py
.\.venv\Scripts\python.exe .\week2\report.py
Start-Process .\ml\runs\week2-01\report.html
Import-Csv .\ml\runs\week2-01\leaderboard.csv | Format-Table
~~~

The verifier independently recomputes the metrics from validation predictions and checks that loading the exported model reproduces next7.csv. If you run again, use --out ml/runs/week2-02 with train.py, then pass ml/runs/week2-02 as the positional folder to verify.py and report.py. Old folders are preserved.

## 6. Interpret the included reference experiment

Open week2/results/report.html in your browser. Results are from the prepared Week 1 reference sample, run in Python 3.12 on Linux. Hardware and versions can affect last digits. Native model files do not need to be identical across runs.

| Model | Pooled WAPE | MAE | RMSE | Bias |
|---|---:|---:|---:|---:|
| Seasonal Naive | 41.2430% | 0.4730 | 0.7404 | -0.0586 |
| LightGBM | 35.2521% | 0.4043 | 0.6549 | -0.0859 |
| XGBoost | 35.2193% | 0.4039 | 0.6572 | -0.0890 |

XGBoost led by 0.033 percentage points over LightGBM and 6.024 points over Seasonal Naive, a 14.61% relative reduction in WAPE versus the baseline. This is a validation result for fixed configurations. Three weeks provide limited evidence for a lasting advantage. LightGBM had lower RMSE on every fold. Seasonal Naive performed best for day seven. All three methods underpredicted on average. Examine the large misses in the last week before trusting orders.

- leaderboard.csv gives the overall ranking metrics. by_fold.csv, by_h.csv and by_availability.csv show weekly, horizon and stockout splits.
- predictions.csv contains actual and predicted values for all three models. timing.csv measures fitting and batch forecasting on the machine used.
- selected.ubj is the reference XGBoost model. A different winner would save selected.txt for LightGBM or selected.json for the seasonal rule.
- selection.json records the selected model, parameters, feature order, checksums, versions and refit details. next7_inputs.csv and next7.csv support a forecast replay without access to future actuals.

## 7. Commit only intended files

~~~powershell
git add week2
git status --short
git diff --cached --stat
~~~

Review staged paths, then commit locally if they contain only your intended changes.

~~~powershell
git commit -m "Compare seasonal and boosted retail forecasts across three rolling validation weeks"
~~~

The supplied ignore rules keep generated results and local models out of Git. For a portfolio, publish the summary or charts with attribution if desired. Later evaluate the selected approach once on a separate test period. Week 1 holdout.py expects different columns and should not be used on this run. Leave eval.parquet sealed until Week 3 research choices are frozen.

## Attribution

Derived forecasts use the original Week 1 sample of [FreshRetailNet-50K](https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K) by Dingdong-Inc under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include sampling, lags, time splits, fitted models and aggregated scores. The target is normalised observed sales. Unobserved demand during a stockout cannot be inferred directly from this comparison.
