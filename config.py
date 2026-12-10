"""Settings for the MBX experiment. Credentials come from environment variables, never from files in this folder."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("MBX_DATA_DIR", os.path.join(HERE, "data", "olist"))
OUT_DIR = os.environ.get("MBX_OUT_DIR", os.path.join(HERE, "analysis", "out"))
LOG_DIR = os.environ.get("MBX_LOG_DIR", os.path.join(HERE, "logs"))

MYSQL = dict(host=os.environ.get("MBX_MYSQL_HOST", "127.0.0.1"), port=int(os.environ.get("MBX_MYSQL_PORT", "3306")),
             user=os.environ.get("MBX_MYSQL_USER", "root"), password=os.environ.get("MBX_MYSQL_PASSWORD", ""))
MONGO_URI = os.environ.get("MBX_MONGO_URI", "mongodb://127.0.0.1:27017")

SEED = 2102
SCALES = {"S": 1, "L": 10}           # number of copies of the Olist data
DB_NAME = {"S": "mbx_s", "L": "mbx_l"}
BUDGETS = [0.05, 0.10, 0.25, 0.50]   # share beta of the data size D
OPS_PER_RUN = {"S": 2000, "L": 300}  # operations per timed run (fewer on L: unindexed reads take ~1 s there)
RUNS = 3

# measurement harness (Section III-E of the paper)
READ_WARMUP, READ_TIMED = 3, 10      # untimed warm-up executions, timed executions (different parameters)
WRITE_REPS = 200                     # executions of each write before and after a candidate is built
WRITE_TRIM = 0.05                    # slowest share dropped from write timings
LAMBDA = 1.0                         # weight of the write term in score (2)

if os.environ.get("MBX_QUICK"):      # smoke test only: tiny runs, separate output folder
    WRITE_REPS, RUNS, OPS_PER_RUN, BUDGETS = 20, 1, {"S": 100, "L": 50}, [0.10]
    OUT_DIR = os.path.join(HERE, "analysis", "quick")
