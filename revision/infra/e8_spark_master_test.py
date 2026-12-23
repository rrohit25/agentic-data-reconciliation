"""Unset SPARK_MASTER must fail before a Spark session starts."""
import os
import sys

os.environ.pop("SPARK_MASTER", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import spark_recon  # noqa: E402

try:
    spark_recon.make_spark("unset-master", "arm", 1, 4099)
except SystemExit as exc:
    text = str(exc)
    if "127.0.0.1:7077" not in text or "unset" not in text:
        raise SystemExit(f"SPARK_MASTER_TEST_FAIL {text}")
    print("SPARK_MASTER_TEST_OK", text)
else:
    raise SystemExit("SPARK_MASTER_TEST_FAIL make_spark returned")
