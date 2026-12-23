"""Pin Spark workers to this repo's Python 3.11 before any SparkSession starts."""
import os
from pathlib import Path

_PY = Path(__file__).resolve().parents[1] / ".venv311" / "bin" / "python"
if _PY.is_file():
    os.environ["PYSPARK_PYTHON"] = str(_PY)
    os.environ["PYSPARK_DRIVER_PYTHON"] = str(_PY)
os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
