# SupplyMind AI | Week 1 on Windows 11

Start here. This folder includes the previous ML starter, a real 100-pair reference sample and new download, preparation, exploration and test scripts. The raw 4.5 million training rows and the official evaluation file are separate downloads. The reference sample is already viewable in ml/prepared/reference/explore.html. Open that file in a browser. The offline report uses no remote libraries.

## Day 1 | Project setup

1. Extract the complete archive to a writable location such as C:\Users\YourName\Projects. Open **SupplyMind-AI** in VS Code using File > Open Folder. Check that README.md and ml are visible together. Use a fresh folder to preserve older work.
2. Install [Python for Windows](https://www.python.org/downloads/windows/) with a 64-bit Python 3.12 runtime, [VS Code](https://code.visualstudio.com/), Microsoft's [Python extension](https://marketplace.visualstudio.com/items?itemName=ms-python.python) and [Git for Windows](https://git-scm.com/download/win). A previously installed Python 3.11 also works with the script syntax. Replace 3.12 with 3.11 in both launcher commands. Use the same version throughout. Node, Java, Docker and notebook servers are unnecessary this week.
3. Select Terminal > New Terminal and choose PowerShell. Run all commands from the project root. Do not enter the ml directory.

~~~powershell
Get-Location
Test-Path .\ml\prepare.py
py -3.12 --version
git --version
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\ml\requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pip freeze | Out-File -Encoding ascii requirements-lock.txt
~~~

4. Press Ctrl+Shift+P, select Python: Select Interpreter, then select .venv\Scripts\python.exe. The commands below work even with virtual environment activation disabled. Do not change PowerShell policy.
5. Run the tests. Five use small fixtures and five use the reference sample. The scripts use two CPU threads for model operations.

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s ml -v
~~~

## Day 2 | Source and version checks

~~~powershell
.\.venv\Scripts\python.exe .\ml\download.py
~~~

The downloader fetches the same pinned official revision for each file, writes a temporary download first, and verifies SHA-256. A second run checks previously downloaded files. A mismatch stops the process. Keep the raw files unchanged. The evaluation file is hashed but its labels stay out of Week 1.

If the download fails, use the download buttons in [this version of the dataset](https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K/tree/c374e85975c82816c495acfa904cc55ab14a47d3/data) and put train.parquet and eval.parquet in ml/data/. Re-run the command above. Check that Windows did not add a duplicate extension or a number to either filename. The two raw files total about 115 MB.

## Day 3 | Select complete histories

~~~powershell
.\.venv\Scripts\python.exe .\ml\prepare.py
~~~

If you cannot download the source files, substitute the following command for the command above. Both routes write to ml/prepared/my-run. Choose one. The offline path rechecks the prepared real sample and rebuilds the features and splits. It cannot resample different keys.

~~~powershell
.\.venv\Scripts\python.exe .\ml\prepare.py --offline
~~~

The online path scans 50,000 distinct store-product keys and chooses 100 with seed 42, matching run.py. A second pass reads the full columns in 16,384-row batches and selects all 90 days for each chosen pair. This avoids expanding millions of hourly arrays into a single pandas table. All further cleaning and checks apply to the selected histories.

## Day 4 | Inspect the cleaning audit

~~~powershell
Get-Content .\ml\prepared\my-run\audit.json
Import-Csv .\ml\prepared\my-run\daily_preview.csv | Select-Object -First 4 | Format-Table dt,store_id,product_id,sale_amount,stock_hour6_22_cnt
~~~

The pipeline parses dates, sorts by store, product and date, verifies a complete daily calendar and confirms that keys are unique. It stops on missing values, non-finite quantities, negative sales, malformed hourly arrays, nonbinary availability flags or inconsistent daily totals. The stockout check sums indices 6 to 21 inclusive. The sales check sums all 24 hourly values using a small floating-point tolerance.

Expect 9,000 rows, 95 stores, 74 products, 100 distinct combinations and 90 days per pair. The interval is 28 March to 25 June 2024. There are no missing fields or duplicate daily keys in this sample. No sample rows required deletion. Keep the 325 rows with zero sales and 4,033 rows with at least one stockout hour in the reporting window. These groups can overlap. Availability for part of the day does not prove that the whole day's demand was met.

## Day 5 | Inspect the initial training period

~~~powershell
.\.venv\Scripts\python.exe .\ml\explore.py
Start-Process .\ml\prepared\my-run\explore.html
~~~

The browser report covers days 1 to 69. Compare weekdays and weekends. Hover over the three charts. Find a low-sales day with a recorded stockout and a low-sales day without one. Explain why observed sales alone cannot distinguish weak demand from limited stock. Write three observations and a limitation in your project notes. The 90-day by_day.csv is a coverage audit. Use weekday_train_only.csv and the report for exploratory decisions.

## Day 6 | Verify the forecast inputs

A forecast is issued at the close of day t. Each row predicts observed sales on t+h for h from 1 to 7. The first origin requires 28 consecutive days of history. Repeated store-product target dates across different forecast origins are expected.

| Field | Use |
|---|---|
| store_id, product_id | Pair identity for grouping and inspection |
| dt, target | Origin date and target date, kept as metadata |
| last | Observed sales on t |
| week | Same weekday last week, t+h-7 |
| mean7, mean28 | Rolling means through t |
| oos7 | Stockout hours over the last seven days through t |
| h, weekday | Forecast horizon and target weekday with Monday equal to zero |
| actual | Observed target sales. Never include in the feature matrix. |

The JSON audit lists the seven supported inputs. Use the training and validation files with matching suffixes. The splits overlap as time advances. Never concatenate the three training files. Never shuffle for a random split. No global fitting or imputation is needed for the first tree baseline.

| Cutoff | Training examples | Validation dates | Validation examples |
|---|---:|---|---:|
| 69 / 4 June | 26,600 | 5 to 11 June | 700 |
| 76 / 11 June | 31,500 | 12 to 18 June | 700 |
| 83 / 18 June | 36,400 | 19 to 25 June | 700 |

~~~powershell
.\.venv\Scripts\python.exe -c "import pandas as pd; d=pd.read_parquet('ml/prepared/my-run/train_69.parquet'); print(d.shape); print(d.head().to_string(index=False))"
~~~

Expect (26600, 12). For every fold, all fitting target dates are at or before the cutoff. Validation features stop at the cutoff. Keep eval.parquet closed until you freeze model choices. The original run.py is for Week 2. It regenerates the same features from raw daily data. holdout.py is reserved for a later final score.

## Day 7 | Save your work locally

~~~powershell
git init
git add .gitignore README.md ml requirements-lock.txt
git status --short
git diff --cached --stat
~~~

Before committing confirm that no .venv, source files under ml/data, generated files under ml/prepared, credentials or model binaries are staged. Use your configured Git identity.

~~~powershell
git commit -m "Prepare FreshRetailNet sample and chronological forecast splits"
~~~

This creates only a local commit. The Git ignore rules exclude data outputs. In a fresh Git clone, run download.py, then run prepare.py with --out ml/prepared/reference to regenerate the real test fixtures before running the complete suite. Other experiments need a fresh output directory, for example --out ml/prepared/run02. Pass the same directory as a positional argument to explore.py.

## Troubleshooting

- Missing py launcher. Restart the terminal after Python setup. If python --version shows 3.11 or 3.12, python -m venv .venv works too.
- Missing module. Run the pip install line with the exact .venv interpreter. Verify that Test-Path .\ml\prepare.py returns True.
- Running a second time. The preparation command preserves earlier runs. Give the new run a different --out path.
- A checksum fails. Keep the failed file separate, verify the release and download again. Never edit the official hash to force acceptance.
- Memory limits. Close extra applications or try --pairs 20 --out ml/prepared/small. The reference numbers apply only to 100 pairs.

## Data attribution and scope

Contains a selected and transformed subset of [FreshRetailNet-50K](https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K) by Dingdong-Inc, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [Wang et al., 2025](https://arxiv.org/abs/2505.16319). Revision c374e85975c82816c495acfa904cc55ab14a47d3. Changes include seeded selection, date conversion, stockout flags, aggregation, lag features and chronological splits. Retain attribution when sharing derived data. Quantities are normalised observed sales. Do not present them as actual units sold in Sri Lanka, currency values or confirmed lost demand.
