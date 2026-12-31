# MBX: measured, budget-aware index selection for MySQL and MongoDB

Code, workload and results for the SEG2102 paper *Balancing Retrieval Performance and Index Storage:
Workload-Aware Index Selection for MySQL and MongoDB*.

MBX picks secondary indexes for one logical workload in both MySQL and MongoDB. It builds each candidate
index, hides it (MySQL invisible index, MongoDB hidden index), measures the read benefit by switching it on
and off, measures the write overhead and the real on-disk size, and then greedily picks the set with the
highest net benefit per byte within a storage budget.

## Contents

| File | What it does |
|---|---|
| `notebooks/1_run_experiment.ipynb` | **Start here.** Runs the code live on both databases: data check, the 8 queries and 3 writes, the hidden-index effect on Q1, and MBX with its evaluation in quick mode. |
| `notebooks/2_results_and_figures.ipynb` | Rebuilds the result tables (VII–XII) and Figs. 3–7 of the paper from the raw logs and checks 356 numbers in those tables against the paper. Needs no database. |
| `config.py` | Settings: budgets, scales, runs, operations per run. Connection details come from environment variables. |
| `olist.py` | Reads the Olist CSV files and makes the ten-times larger copy (scale L). |
| `engines.py` | One adapter per engine: load data, create / hide / show / drop an index, measure its size, run and time the 8 reads and 3 writes. |
| `workload.json`, `workload.py` | The logical workload (Q1–Q8, W1–W3), the R95 and R50 mixes, and parameter generation. |
| `advisor.py` | Candidate generation, the measurement harness, the MBX greedy selector and the estimate-based C2 baseline. |
| `runner.py` | Runs the `load`, `advise` and `evaluate` steps; can resume after an interruption. |
| `stats.py` | Wilcoxon signed-rank test, Spearman correlation and IQR (NumPy only). |
| `analysis.py` | Builds the result tables (CSV) and Figs. 3–7 of the paper from the run logs. |
| `diagrams.py` | Draws Fig. 1 (architecture) and Fig. 2 (workflow). |
| `scripts/mysql_schema.sql` | The MySQL tables (same DDL as `engines.py`). |
| `scripts/mysql_workload.sql` | MySQL: the 8 queries and 3 writes with sample values, plus an invisible-index demo. Changes nothing permanently. |
| `scripts/mongodb_workload.py` | MongoDB: the same 8 queries and 3 writes, plus a hidden-index demo. Changes nothing permanently. |
| `scripts/mongodb_workload.js` | The same MongoDB script in the MongoDB shell language, for mongosh or the shell inside MongoDB Compass. |
| `check_setup.py` | Checks both servers and prints the rows / documents loaded at scales S and L. |
| `show_results.py` | Prints the result tables of the paper from `analysis/out/`. |
| `q1_plan_check.py` | Shows the Q1 plan with no index, an invisible index and a visible index (Section IV of the paper). |
| `screenshots/` | Screenshots of the runs described under "Evidence of execution". |
| `analysis/out/` | The results used in the paper: per-operation logs, per-run totals, chosen index sets, tables and figures. |
| `dataset/` | The Olist dataset as zip files, with its licence and `unpack.py`, which restores the nine CSV files. |

The data is the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce),
shared here unchanged under its licence, [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), for
non-commercial use. Run `python dataset/unpack.py` once to unpack it into `data/olist/`.

## Environment used in the paper

- Windows 11, Intel Core i7-12650H, 16 GB RAM
- MySQL 8.4.13 (InnoDB buffer pool 4 GB) and MongoDB 8.0.12 (WiredTiger cache 4 GB), local servers bound to 127.0.0.1
- Python 3.13 with the packages in `requirements.txt`

## Run the notebooks

The notebooks are saved with their outputs, so they can be read on GitHub without running anything.

```powershell
pip install -r requirements.txt notebook
jupyter notebook notebooks
```

- **Results (no database needed):** open `2_results_and_figures.ipynb` and choose *Run > Run All Cells*. It takes about half a minute.
- **Live run:** start MySQL and MongoDB, open `1_run_experiment.ipynb` and choose *Run > Run All Cells*. It asks for the two database logins
  (or reads the environment variables below) and loads the data if needed. It takes about 30 minutes, mostly the MongoDB advisor. Quick mode uses few operations, so its times and chosen sets vary from run to run and differ from the paper's full run.

## How to run the scripts

Set the connection details as environment variables (never commit passwords):

```powershell
$env:MBX_MYSQL_USER = "root"
$env:MBX_MYSQL_PASSWORD = "<your MySQL password>"
$env:MBX_MONGO_URI = "mongodb://<user>:<password>@127.0.0.1:27017/?authSource=admin"
$env:MBX_DATA_DIR = "C:\path\to\data\olist"   # only if the data is not in data/olist/
```

Then, for each engine (`mysql`, `mongodb`), run scale S first and then scale L:

```powershell
pip install -r requirements.txt
python dataset/unpack.py                    # once: unpacks the data into data/olist/
python runner.py load     --engine mysql --scale S
python runner.py advise   --engine mysql --scale S
python runner.py evaluate --engine mysql --scale S
python runner.py load     --engine mysql --scale L
python runner.py advise   --engine mysql --scale L
python runner.py evaluate --engine mysql --scale L
python analysis.py
```

Scale L evaluates C0, C1 and the MBX sets chosen on scale S. Set `MBX_QUICK=1` for a short smoke test
(results go to `analysis/quick/`). Absolute times depend on the machine; compare configurations only within one run.

### Quick checks after loading

```powershell
python check_setup.py                       # servers, versions, rows / documents at S and L
mysql -u root -p -t -vvv < scripts\mysql_workload.sql
python scripts\mongodb_workload.py
mongosh "<connection string>" scripts\mongodb_workload.js   # or paste it into the _MONGOSH tab of Compass
python q1_plan_check.py                     # Q1 plan: no index / invisible / visible
python show_results.py                      # result tables of the paper
```

## Evidence of execution

The screenshots in [`screenshots/`](screenshots/) were taken on the machine described above, from a PowerShell
window running each command against the loaded databases. Long outputs are split over several screenshots
("output part i of n"), and the full text of each run is saved next to it as a `.txt` file.

| Screenshot | What it shows |
|---|---|
| `01_check_setup_1.png` | Both servers running (MySQL 8.4.13, MongoDB 8.0.12) and the rows / documents loaded at scales S and L. |
| `02_mysql_workload_1.png` … `_7.png` | `scripts/mysql_workload.sql`: the 8 queries with their timings, the 3 writes and their rollback, and an invisible index that the optimiser ignores until it is made visible (EXPLAIN before and after, index size). |
| `03_mongodb_workload_1.png` … `_2.png` | `scripts/mongodb_workload.py`: the same 8 queries return the same results as MySQL; the 3 writes and their undo; a hidden index ignored (COLLSCAN) and then used (IXSCAN) once visible. |
| `04_q1_plan_check_1.png` | Q1 takes about 400 ms with no index, but about 45 ms once the index exists, even while it is invisible, because its statistics change the join plan (Section IV of the paper). |
| `05_advisor_quick_mysql_1.png` … `_2.png` | A live MBX run on MySQL in quick mode (`MBX_QUICK=1`): 18 candidates built hidden, their write cost and benefit measured, and the sets chosen. |
| `06_advisor_quick_mongodb_1.png` … `_2.png` | The same live quick run on MongoDB. |
| `07_analysis_1.png` | `analysis.py` rebuilding the result tables and Figs. 3–7 from the run logs. Running it again reproduced the 8 result CSV files byte for byte. |
| `08_results_S_1.png` | Total workload time, index storage and change against C0 at scale S, both mixes (Tables VII and VIII). |
| `09_results_L_1.png` | The same at scale L (Table IX). |
| `10_results_sizes_ranks_correctness_1.png` | Index sizes of the same logical index in both engines, rank agreement between S and L (Table X), and the result check: 0 mismatches. |
| `11_compass_mongosh_workload_1.png` | `scripts/mongodb_workload.js` run in the MongoDB shell inside MongoDB Compass: the same results as 03, written in MongoDB's own query language. |
| `12_compass_orders_collection_1.png` | The `mbx_s.orders` collection in MongoDB Compass: 99,441 order documents with embedded customer, items, payments and review. |

The quick runs (05, 06) use 100 operations, one run and one 10% budget. They show that the code runs end to end;
their chosen sets are not the results of the paper, which come from the full runs in `analysis/out/`
(2,000 operations per run at S, 300 at L, three runs, budgets 5–50%). The demo indexes in 02 and 03 are built
once on an idle database, so their sizes can differ a little from the sizes the harness measured during the
experiment (`analysis/out/rq3_index_sizes.csv`).

Figs. 1 and 2 of the paper are in [`analysis/figures/`](analysis/figures/), Figs. 3–7 are in
[`analysis/out/`](analysis/out/), and Figs. 8 and 9 are cropped from [`screenshots/`](screenshots/). The tables are in
[`analysis/out/`](analysis/out/). `show_results.py` prints the same numbers as Tables VII–X of the paper.
