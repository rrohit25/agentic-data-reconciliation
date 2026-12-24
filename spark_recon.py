"""Spark + Kafka implementation of three systems (full_batch, conv_locked, proposed).

Sources are Parquet datasets partitioned by event hour (one dataset per system per snapshot).
Change data capture is a real Kafka topic per system; the proposed system consumes the
offset range for each snapshot transition to learn which partitions changed. All cost
numbers (bytes read, records read, shuffle bytes, executor CPU) come from Spark's own
stage metrics through the REST API, not from a model. Run with .venv311 against the
standalone cluster from spark_cluster.sh and the Kafka broker on localhost:9092.
"""
import argparse
import hashlib
import json
import math
import multiprocessing as mp
import os
import shutil
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from kafka import KafkaProducer, KafkaConsumer, TopicPartition
from kafka.admin import KafkaAdminClient, NewTopic
from pyspark.sql import SparkSession, functions as F, types as T_

from recon import engine as E, gen as G, scoring as SC, systems as S
from recon.mv_baseline import (
    AlwaysRerun, _before, compare_residues, pack_residue, session_script as e2_session_script,
)
from run_perf import make_workload, WORKLOADS, THRESHOLDS

_ROOT = os.path.dirname(os.path.abspath(__file__))
JARS = ",".join(os.path.join(_ROOT, "tools", "jars", j) for j in os.listdir(os.path.join(_ROOT, "tools", "jars")))
BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP", "localhost:9092")
BUCKET_SIZE = 8


def spark_master():
    """Cluster mode has no localhost default. Local runs set SPARK_MASTER=local[N]."""
    master = os.environ.get("SPARK_MASTER", "").strip()
    if not master:
        raise SystemExit(
            "SPARK_MASTER is unset. Refusing to start on spark://127.0.0.1:7077. "
            "Set SPARK_MASTER=local[N] for a local run, or source spark_runtime.env."
        )
    return master


# ----------------------------------------------------------------- the world (not timed)
def export_snapshot(W, T, root):
    snap = W.build_snapshot(T)
    out, counts = {}, {}
    for name, cols in snap.items():
        p = f"{root}/T{int(T)}/{name}"
        if os.path.exists(p):
            shutil.rmtree(p)
        # One file per hour directory, one row group per shard: hour prunes directories and the
        # shard predicate skips row groups through Parquet min/max statistics.
        pid = cols["hour"].astype(np.int64) * G.SHARDS + cols["shard"]
        order = np.argsort(pid, kind="stable")
        sp = pid[order]
        rest = {k: v[order] for k, v in cols.items() if k != "hour"}
        rest["pid"] = sp.astype(np.int32)
        schema = pa.table({k: v[:0] for k, v in rest.items()}).schema
        for h in np.unique(cols["hour"]):
            a, b = np.searchsorted(sp, h * G.SHARDS), np.searchsorted(sp, (h + 1) * G.SHARDS)
            os.makedirs(f"{p}/hour={int(h)}", exist_ok=True)
            with pq.ParquetWriter(f"{p}/hour={int(h)}/part-0.parquet", schema) as wtr:
                for s_ in range(G.SHARDS):
                    lo = a + np.searchsorted(sp[a:b], h * G.SHARDS + s_)
                    hi = a + np.searchsorted(sp[a:b], h * G.SHARDS + s_ + 1)
                    if hi > lo:
                        wtr.write_table(pa.table({k: v[lo:hi] for k, v in rest.items()}, schema=schema))
        out[name] = p
        counts[name] = np.bincount(pid, minlength=W.n_pid)
    return out, counts


def publish_cdc(W, T_prev, T, producer, topics):
    """One Kafka record per inserted row, per system, for the transition (T_prev, T]."""
    src = W.src
    pid_all = src["hour"].astype(np.int64) * G.SHARDS + src["shard"]
    sent = {}
    m = (src["hour"] >= T_prev) & (src["hour"] < T)
    rows = {"billing": np.nonzero(m)[0]}
    for d in W.dests:
        rows[d.name] = np.nonzero(W.eligible & (d.arrival > T_prev) & (d.arrival <= T))[0]
    for name, idx in rows.items():
        for i in idx:
            producer.send(topics[name], json.dumps({"pid": int(pid_all[i]), "txn_id": int(src["txn_id"][i]),
                                                    "cents": int(W.src_cents[i]), "ts": float(src["event_ts"][i])}).encode())
        sent[name] = int(len(idx))
    producer.flush()
    return sent


def end_offsets(topics):
    if topics is None:
        raise SystemExit("kafka CDC topic list is missing")
    c = KafkaConsumer(bootstrap_servers=BOOTSTRAP)
    out = {}
    try:
        for t in topics:
            part_ids = c.partitions_for_topic(t)
            if not part_ids:
                raise SystemExit(f"kafka topic has no partitions: {t}")
            parts = [TopicPartition(t, p) for p in part_ids]
            ends = c.end_offsets(parts)
            if not ends:
                raise SystemExit(f"kafka end offsets missing for {t}")
            topic_offsets = {}
            for tp, off in ends.items():
                if off is None:
                    raise SystemExit(f"kafka end offset missing for {t} partition {tp.partition}")
                topic_offsets[str(tp.partition)] = off
            out[t] = topic_offsets
    finally:
        c.close()
    return out


# ----------------------------------------------------------------- metrics from Spark REST
class Metrics:
    def __init__(self, spark):
        self.sc = spark.sparkContext
        self.base = self.sc.uiWebUrl.rstrip("/") + f"/api/v1/applications/{self.sc.applicationId}"

    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=30) as r:
            return json.loads(r.read())

    def wait_for_workers(self, timeout_s):
        """Observe registered workers on this application's Spark REST API."""
        expected = set(os.environ["E8_EXECUTOR_HOSTS"].split(","))
        hosts_path = os.environ.get("E8_CACHE_HOSTS", "/opt/recon/e8_cache_hosts")
        with open(hosts_path, encoding="utf-8") as hosts_file:
            aliases = {address: name for name, address in map(str.split, hosts_file) if name in expected}
        deadline = time.monotonic() + timeout_s
        while True:
            hosts = []
            for executor in self._get("/executors"):
                if executor["id"] != "driver" and executor["isActive"]:
                    address = executor["hostPort"].rsplit(":", 1)[0]
                    short_name = address.partition(".")[0]
                    hosts.append(aliases.get(address, short_name if short_name in expected else address))
            if len(hosts) == len(expected) and set(hosts) == expected:
                return ",".join(sorted(hosts))
            if time.monotonic() >= deadline:
                raise RuntimeError(f"expected registered Spark workers {sorted(expected)}, observed {sorted(hosts)}")
            time.sleep(2)

    def for_group(self, group):
        time.sleep(0.3)
        jobs = [j for j in self._get("/jobs") if j.get("jobGroup") == group]
        stage_ids = {s for j in jobs for s in j["stageIds"]}
        tot = dict(input_bytes=0, input_records=0, shuffle_read_bytes=0, shuffle_write_bytes=0,
                   executor_cpu_s=0.0, executor_run_s=0.0, stages=0, jobs=len(jobs))
        # shuffle_s is owned here and nowhere else. It is the sum of task shuffle-write
        # time on completed stage attempts (Spark 3.5 stage API field shuffleWriteTime,
        # nanoseconds, already the aggregate of task metrics). Jackson omits the field
        # when it is the default, so a missing key is not a zero.
        write_ns = 0
        write_present = 0
        write_absent = 0
        for sid in stage_ids:
            try:
                attempts = self._get(f"/stages/{sid}")
            except urllib.error.HTTPError:
                tot["stages_missing"] = tot.get("stages_missing", 0) + 1
                continue
            for a in attempts:
                if a.get("status") not in ("COMPLETE",):
                    continue
                tot["stages"] += 1
                tot["input_bytes"] += a.get("inputBytes", 0)
                tot["input_records"] += a.get("inputRecords", 0)
                tot["shuffle_read_bytes"] += a.get("shuffleReadBytes", 0)
                tot["shuffle_write_bytes"] += a.get("shuffleWriteBytes", 0)
                tot["executor_cpu_s"] += a.get("executorCpuTime", 0) / 1e9
                tot["executor_run_s"] += a.get("executorRunTime", 0) / 1e3
                if "shuffleWriteTime" in a:
                    write_present += 1
                    write_ns += a["shuffleWriteTime"]
                else:
                    write_absent += 1
        if write_present and write_absent == 0:
            tot["shuffle_s"] = write_ns / 1e9
            tot["shuffle_write_time"] = "present"
        else:
            tot["shuffle_s"] = None
            tot["shuffle_write_time"] = "missing"
        # Stage inputBytes also counts reads of persisted blocks; the SQL scan metric counts whole
        # Parquet files touched (an upper bound when row groups are skipped).
        job_ids = {j["jobId"] for j in jobs}
        tot["parquet_files_bytes"], tot["parquet_files"] = 0, 0
        for e in self._get("/sql?details=true&planDescription=false&length=100000"):
            if not job_ids & set(e.get("successJobIds", []) + e.get("failedJobIds", []) + e.get("runningJobIds", [])):
                continue
            for n in e.get("nodes", []):
                if not n["nodeName"].startswith("Scan parquet"):
                    continue
                for m in n.get("metrics", []):
                    if m["name"] == "size of files read":
                        tot["parquet_files_bytes"] += parse_size(m["value"])
                    elif m["name"] == "number of files read":
                        tot["parquet_files"] += int(str(m["value"]).replace(",", "").split()[0])
        return tot


_UNITS = {"B": 1, "KiB": 1 << 10, "MiB": 1 << 20, "GiB": 1 << 30, "TiB": 1 << 40}


def parse_size(v):
    v = str(v).strip().split("\n")[-1].split("(")[0].strip()
    num, unit = v.split()
    return int(float(num.replace(",", "")) * _UNITS[unit])


# ----------------------------------------------------------------- comparison in Spark
def pid_filter(pids):
    """hour IN (...) prunes directories; pid IN (...) is pushed to Parquet row-group statistics."""
    pids = sorted(int(p) for p in pids)
    return F.col("hour").isin(sorted({p // G.SHARDS for p in pids})) & F.col("pid").isin(pids)


def src_df(spark, path, hours=None, pids=None, amount_min=None):
    df = spark.read.parquet(path)
    if hours is not None:
        df = df.where(F.col("hour").between(hours[0], hours[1] - 1))
    if pids is not None:
        df = df.where(pid_filter(pids))
    # Keep every source row and its state. Eligibility is applied in the classifier, not by
    # dropping rows. A closed ineligible key with no destination is not MISSING.
    df = df.withColumn("cents", F.round(F.col("amount") * 100).cast("long")).withColumn(
        "pid", (F.col("hour") * G.SHARDS + F.col("shard")).cast("int")).withColumn(
        "completed", F.col("state") == int(G.COMPLETED))
    if amount_min is not None:
        df = df.where(F.col("cents") >= amount_min)
    return df.select("txn_id", "cents", "completed", F.col("state").cast("int").alias("state"),
                     F.col("currency").cast("int").alias("currency"), "merchant", "service",
                     "event_ts", "pid")


def dst_df(spark, path, tf, hours=None, pids=None):
    df = spark.read.parquet(path)
    if hours is not None:
        df = df.where(F.col("hour").between(hours[0], hours[1] - 1))
    if pids is not None:
        df = df.where(pid_filter(pids))
    amt = F.round(F.col("amount") * 100).cast("long") if tf["unit"] == "dollars" else F.col("amount").cast("long")
    df = df.withColumn("dc", amt * tf["sign"]).withColumn("dstate", (F.col("state") - tf["state_base"]).cast("int")) \
           .withColumn("pid", (F.col("hour") * G.SHARDS + F.col("shard")).cast("int"))
    return df.select("txn_id", "dc", F.col("currency").cast("int").alias("dcur"), F.col("merchant").alias("dm"),
                     "dstate", "pid")


def classify(src, dst, T, bound):
    agg = dst.groupBy("txn_id").agg(F.count(F.lit(1)).alias("n"), F.first("dc").alias("dc"), F.first("dcur").alias("dcur"),
                                    F.first("dm").alias("dm"), F.first("dstate").alias("dstate"))
    j = src.join(agg, "txn_id", "left")
    c = F.col
    cls = (F.when(c("n").isNull(), F.when(c("event_ts") + bound <= T, G.MISSING).otherwise(0))
           .when(c("n") > 1, G.DUPLICATE)
           .when(c("dstate").isin(*G.PRED_COMPLETED), G.INCOMPLETE)
           .when(c("dstate") != G.COMPLETED, G.BAD_TRANSFORM)
           .when((c("dc") != c("cents")) & ((c("dc") == c("cents") * 100) | (c("dc") * 100 == c("cents")) | (c("dc") == -c("cents"))), G.BAD_TRANSFORM)
           .when((c("dc") != c("cents")) | (c("dcur") != c("currency")) | (c("dm") != c("merchant")), G.ATTR_MISMATCH)
           .otherwise(0))
    return j.withColumn("cls", cls).where(c("cls") > 0).select("txn_id", "cls", "cents", "service", "merchant", "pid")


def faithful_projected(src, dst, T, bound):
    """Same class rules as faithful_record on the frames digest_compare fetches.

    MISSING is only a completed source key with no destination after the delay bound.
    A non-completed key that has a destination row is UNRESOLVED. A non-completed key
    with no destination is not a finding.
    """
    agg = dst.groupBy("txn_id").agg(
        F.count(F.lit(1)).alias("n"), F.first("dc").alias("dc"), F.first("dcur").alias("dcur"),
        F.first("dm").alias("dm"), F.first("dstate").alias("dstate"))
    j = src.join(agg, "txn_id", "left")
    n = F.coalesce(F.col("n"), F.lit(0))
    completed = F.col("completed")
    elig = completed
    one = elig & (n == 1)
    dc_c, cents = F.col("dc"), F.col("cents")
    st_diff = F.col("dstate") != F.lit(int(G.COMPLETED))
    pred = F.col("dstate").isin(*[int(x) for x in G.PRED_COMPLETED])
    amt_diff = dc_c != cents
    tf_amt = amt_diff & ((dc_c == cents * 100) | (dc_c * 100 == cents) | (dc_c == -cents))
    attr = (amt_diff & ~tf_amt) | (F.col("dcur") != F.col("currency")) | (F.col("dm") != F.col("merchant"))
    cls = (F.when(~completed & (n > 0), F.lit(int(G.UNRESOLVED)))
           .when(elig & (n == 0) & (F.col("event_ts") + float(bound) <= float(T)), F.lit(int(G.MISSING)))
           .when(elig & (n > 1), F.lit(int(G.DUPLICATE)))
           .when(one & pred, F.lit(int(G.INCOMPLETE)))
           .when(one & st_diff, F.lit(int(G.BAD_TRANSFORM)))
           .when(one & tf_amt, F.lit(int(G.BAD_TRANSFORM)))
           .when(one & attr, F.lit(int(G.ATTR_MISMATCH)))
           .otherwise(F.lit(0)))
    src_findings = (j.withColumn("cls", cls).where(F.col("cls") > 0)
                    .select("txn_id", "cls", "cents", "service", "merchant", "pid"))
    orph = (dst.join(src.select("txn_id").dropDuplicates(), "txn_id", "left_anti")
            .select(F.col("txn_id"), F.lit(int(G.UNRESOLVED)).alias("cls"), F.col("dc").alias("cents"),
                    F.lit(-1).alias("service"), F.col("dm").alias("merchant"), F.col("pid")))
    return src_findings.unionByName(orph)


def _empty_findings():
    return pd.DataFrame({c: pd.Series(dtype=t) for c, t in (
        ("txn_id", "int64"), ("cls", "int64"), ("cents", "int64"),
        ("service", "int64"), ("merchant", "int64"), ("pid", "int64"))})


def faithful_record(spark, spath, dpath, tf, T, bound, hours=None, pids=None, amount_min=None, timers=None):
    """Record-level findings with the same class rules as engine.compare_rows.

    Only discrepancy rows are collected. Row and byte accounts use the same
    widths as the emulator (eligible source 32 bytes, other source keys 8, destination 23).
    """
    timers = timers if timers is not None else {}
    s = _hour_filter(spark.read.parquet(spath), hours, pids)
    d = _hour_filter(spark.read.parquet(dpath), hours, pids)
    s_cents = F.round(F.col("amount") * 100).cast("long")
    completed = F.col("state") == int(G.COMPLETED)
    elig = completed if amount_min is None else completed & (s_cents >= int(amount_min))
    s = s.withColumn("cents", s_cents).withColumn("elig", elig).withColumn("completed", completed)
    if tf["unit"] == "dollars":
        dc = F.round(F.col("amount") * 100).cast("long") * int(tf["sign"])
    else:
        dc = F.col("amount").cast("long") * int(tf["sign"])
    d = (d.withColumn("dc", dc)
          .withColumn("dstate", (F.col("state") - int(tf["state_base"])).cast("int")))
    s = s.select("txn_id", "cents", "elig", "completed", F.col("currency").cast("int").alias("currency"),
                 "merchant", "service", "event_ts", "pid")
    d = d.select("txn_id", "dc", F.col("currency").cast("int").alias("dcur"),
                 F.col("merchant").alias("dm"), "dstate", "pid")
    s, d = s.persist(), d.persist()
    t0 = time.perf_counter()
    ns, nd = int(s.count()), int(d.count())
    ne = int(s.where(F.col("elig")).count())
    timers["read_s"] = timers.get("read_s", 0.0) + (time.perf_counter() - t0)
    agg = d.groupBy("txn_id").agg(
        F.count(F.lit(1)).alias("n"), F.first("dc").alias("dc"), F.first("dcur").alias("dcur"),
        F.first("dm").alias("dm"), F.first("dstate").alias("dstate"))
    j = s.join(agg, "txn_id", "left")
    n = F.coalesce(F.col("n"), F.lit(0))
    one = F.col("elig") & (n == 1)
    dc_c, cents = F.col("dc"), F.col("cents")
    st_diff = F.col("dstate") != F.lit(int(G.COMPLETED))
    pred = F.col("dstate").isin(*[int(x) for x in G.PRED_COMPLETED])
    amt_diff = dc_c != cents
    tf_amt = amt_diff & ((dc_c == cents * 100) | (dc_c * 100 == cents) | (dc_c == -cents))
    attr = (amt_diff & ~tf_amt) | (F.col("dcur") != F.col("currency")) | (F.col("dm") != F.col("merchant"))
    cls = (F.when(~F.col("completed") & (n > 0), F.lit(int(G.UNRESOLVED)))
           .when(F.col("elig") & (n == 0) & (F.col("event_ts") + float(bound) <= float(T)), F.lit(int(G.MISSING)))
           .when(F.col("elig") & (n > 1), F.lit(int(G.DUPLICATE)))
           .when(one & pred, F.lit(int(G.INCOMPLETE)))
           .when(one & st_diff, F.lit(int(G.BAD_TRANSFORM)))
           .when(one & tf_amt, F.lit(int(G.BAD_TRANSFORM)))
           .when(one & attr, F.lit(int(G.ATTR_MISMATCH)))
           .otherwise(F.lit(0)))
    src_findings = (j.withColumn("cls", cls).where(F.col("cls") > 0)
                    .select("txn_id", "cls", "cents", "service", "merchant", "pid"))
    orph = (d.join(s.select("txn_id").dropDuplicates(), "txn_id", "left_anti")
            .select(F.col("txn_id"), F.lit(int(G.UNRESOLVED)).alias("cls"), F.col("dc").alias("cents"),
                    F.lit(-1).alias("service"), F.col("dm").alias("merchant"), F.col("pid")))
    t1 = time.perf_counter()
    pdf = src_findings.unionByName(orph).toPandas()
    timers["read_s"] = timers.get("read_s", 0.0) + (time.perf_counter() - t1)
    s.unpersist()
    d.unpersist()
    if pdf.empty:
        pdf = _empty_findings()
    nbytes = int(ne) * E.SRC_REC_W + (ns - ne) * E.SRC_KEY_W + nd * E.DST_REC_W
    return pdf, ns + nd, nbytes


def _hour_filter(df, hours, pids):
    if hours is not None:
        df = df.where(F.col("hour").between(int(hours[0]), int(hours[1]) - 1))
    if pids is not None:
        df = df.where(pid_filter(pids))
    return df


def version_token(spec, versions):
    """Same bytes as systems.snapshot_token, from the version arrays on the context."""
    p0, p1 = (int(x) for x in spec.pid_range())
    parts = [np.ascontiguousarray(versions["billing"][p0:p1]).tobytes()]
    for name in sorted(spec.dests):
        parts.append(name.encode() + b"\0" + np.ascontiguousarray(versions[name][p0:p1]).tobytes())
    return b"\0".join(parts)


class _GuardCtx:
    def __init__(self, T, dest_index):
        self.T = T
        self.dest_index = dest_index


def _tuple_hash(cols):
    # Canonicalize both projections identically. Spark distinguishes INT and LONG.
    return F.xxhash64(*(col.cast("long") for col in cols))


def digest_compare(spark, sp, dp, tf, hours, T, bound, counts, pids=None, timers=None):
    """Bucket digests per (partition, bucket); fetch and compare rows only for mismatched buckets."""
    timers = timers if timers is not None else {}
    nb = np.maximum(1, np.ceil(counts / BUCKET_SIZE)).astype(np.int64)
    meta = spark.createDataFrame(pd.DataFrame({"pid": np.arange(len(nb), dtype=np.int32), "b": nb}))
    s = src_df(spark, sp, hours, pids).join(F.broadcast(meta), "pid")
    d = dst_df(spark, dp, tf, hours, pids).join(F.broadcast(meta), "pid")
    s, d = s.persist(), d.persist()
    t_read = time.perf_counter()
    ns, nd = int(s.count()), int(d.count())
    ne = int(s.where(F.col("completed")).count())
    timers["read_s"] = timers.get("read_s", 0.0) + (time.perf_counter() - t_read)
    # Future runs charge the Parquet rows this digest pass reads. The recorded
    # 3-seed cloud JSONLs are preserved verbatim; the paper tables report the
    # Spark input_bytes, input_records, and shuffle_read_bytes already stored
    # in those files, not this harness account.
    timers["rows_scanned"] = timers.get("rows_scanned", 0) + ns + nd
    timers["bytes"] = timers.get("bytes", 0) + (
        ne * E.SRC_REC_W + (ns - ne) * E.SRC_KEY_W + nd * E.DST_REC_W
    )
    raw_s, raw_d = s, d
    s = raw_s.withColumn("bucket", F.pmod(F.xxhash64("txn_id", F.lit(12345)), F.col("b"))) \
         .withColumn("h", _tuple_hash([F.col("txn_id"), F.col("cents"), F.col("currency"), F.col("state").cast("long"), F.col("merchant").cast("long")]))
    d = raw_d.withColumn("bucket", F.pmod(F.xxhash64("txn_id", F.lit(12345)), F.col("b"))) \
         .withColumn("h", _tuple_hash([F.col("txn_id"), F.col("dc"), F.col("dcur"), F.col("dstate"), F.col("dm").cast("long")]))

    def dig(df, p):
        return df.groupBy("pid", "bucket").agg(
            F.sum(F.col("h").bitwiseAND(F.lit(0xFFFFFFFF))).alias(p + "lo"),
            F.sum(F.shiftrightunsigned(F.col("h"), 32)).alias(p + "hi"),
            F.count(F.lit(1)).alias(p + "n"))

    # Second cache holds the hashes so mismatched buckets are not re-read from Parquet.
    s, d = s.persist(), d.persist()
    # Only completed billing rows are expected at the destination. Keep all
    # raw rows in s2 so a destination for an ineligible key is UNRESOLVED.
    ds, dd = dig(s.where(F.col("completed")), "s"), dig(d, "d")
    bad = ds.join(dd, ["pid", "bucket"], "full_outer").where(
        F.col("slo").isNull() | F.col("dlo").isNull() | (F.col("slo") != F.col("dlo")) | (F.col("shi") != F.col("dhi"))
        | (F.col("sn") != F.col("dn"))).select("pid", "bucket").cache()
    t_hash = time.perf_counter()
    n_bad = bad.count()
    timers["digest_agg_s"] = timers.get("digest_agg_s", 0.0) + (time.perf_counter() - t_hash)
    s2 = s.join(F.broadcast(bad), ["pid", "bucket"], "left_semi").drop("b", "bucket", "h")
    d2 = d.join(F.broadcast(bad), ["pid", "bucket"], "left_semi").drop("b", "bucket", "h")
    res = faithful_projected(s2, d2, T, bound).toPandas()
    for x in (raw_s, raw_d, s, d, bad):
        x.unpersist()
    return res, n_bad


# ----------------------------------------------------------------- systems
def to_residue(pdf, di):
    n = len(pdf)
    return dict(txn_id=pdf["txn_id"].to_numpy(np.int64), cls=pdf["cls"].to_numpy(np.int8), dest=np.full(n, di, np.int8),
                cents=pdf["cents"].to_numpy(np.int64), service=pdf["service"].to_numpy(np.int16),
                merchant=pdf["merchant"].to_numpy(np.int32), pid=pdf["pid"].to_numpy(np.int32))


def cat(parts):
    parts = [p for p in parts if p is not None and len(p["txn_id"])]
    if not parts:
        return {k: np.zeros(0, t) for k, t in (("txn_id", np.int64), ("cls", np.int8), ("dest", np.int8), ("cents", np.int64),
                                                ("service", np.int16), ("merchant", np.int32), ("pid", np.int32))}
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}


class SparkSystem:
    def __init__(self, name):
        self.name = name
        self.cache = {}            # (dest, pid) -> (src_ver, dst_ver, residue)
        self.last = None           # (T, spec, residue)
        self.last_token = None
        self.defect_rate = {}
        self.mv_ready = False
        self.mv_spec = None
        self.mv_res = None
        self.mv_T = None
        self.mv_token = None

    def _zero_info(self, info, strategy, **extra):
        info["strategy"] = strategy
        info.update(read_s=0.0, digest_agg_s=0.0, kafka_s=0.0,
                    rows_scanned=0, bytes=0, digest_s=0.0, open_window_s=0.0)
        info.update(extra)
        return cat([]), info

    def _record_arm(self, spark, ctx, spec, info, strategy, maintenance, dests=None, hours="spec", push_amount=True):
        """Same record comparator the emulator's ConvLocked uses, via faithful_record."""
        W, T, paths, di_of = ctx["W"], ctx["T"], ctx["paths"], ctx["dest_index"]
        if dests is None:
            dests = spec.dests
        if hours == "spec":
            hours = (spec.h0, spec.h1)
        amount = spec.amount_min if push_amount else None
        parts = []
        rows = nbytes = 0
        for dn in dests:
            pdf, scanned, moved = faithful_record(
                spark, paths["billing"], paths[dn], ctx["tf"][dn], T, spec.bound,
                hours=hours, amount_min=amount, timers=info)
            parts.append(to_residue(pdf, di_of[dn]))
            rows += scanned
            nbytes += moved
        res = S.apply_spec_filter(cat(parts), spec, di_of)
        info.update(strategy=strategy, maintenance=maintenance, rows_scanned=rows, bytes=nbytes,
                    digest_agg_s=0.0, kafka_s=0.0, digest_s=0.0, open_window_s=0.0,
                    kafka_records=0, reused_partitions=0)
        return res, info

    def turn(self, spark, ctx, spec):
        T, di_of = ctx["T"], ctx["dest_index"]
        info = {"strategy": None, "kafka_records": 0, "digest_bad_buckets": 0, "reused_partitions": 0,
                "read_s": 0.0, "digest_agg_s": 0.0, "kafka_s": 0.0, "rows_scanned": 0, "bytes": 0}
        if self.name == "always_rerun":
            return self._record_arm(spark, ctx, spec, info, "always_rerun", "rerun")
        if self.name == "mv_full_refresh":
            T = ctx["T"]
            versions = ctx.get("versions")
            if not S.hour_aligned(spec):
                info.update(strategy="unsupported", maintenance="unsupported",
                            reason="non-hour-aligned boundary",
                            read_s=0.0, digest_agg_s=0.0, kafka_s=0.0, rows_scanned=0, bytes=0)
                return cat([]), info
            held = (version_token(self.mv_spec, versions)
                    if self.mv_ready and self.mv_spec is not None and versions is not None else None)
            if (self.mv_ready and held is not None and held == self.mv_token
                    and self.mv_T == T and S.is_refinement(spec, self.mv_spec)):
                kept = S.apply_spec_filter(self.mv_res, spec, ctx["dest_index"])
                self.mv_spec, self.mv_res = spec, kept
                self.mv_token = version_token(spec, versions)
                info.update(strategy="filter_materialized_result", maintenance="follow_up",
                            read_s=0.0, digest_agg_s=0.0, kafka_s=0.0, rows_scanned=0, bytes=0,
                            reused_partitions=0, digest_s=0.0, open_window_s=0.0)
                return kept, info
            initial = not self.mv_ready
            res, info = self._record_arm(
                spark, ctx, spec, info,
                "initial_materialization" if initial else "materialized view with full refresh",
                "initial" if initial else "refresh")
            self.mv_spec, self.mv_res, self.mv_T = spec, res, T
            self.mv_token = version_token(spec, versions) if versions is not None else None
            self.mv_ready = True
            return res, info
        if self.name == "full_batch":
            # Whole snapshot, no amount pushdown, then the specification filter. Matches FullBatch.
            return self._record_arm(spark, ctx, spec, info, "full_scan", "scan",
                                    dests=ctx["W"].dest_names(), hours=None, push_amount=False)
        if self.name == "conv_locked":
            return self._record_arm(spark, ctx, spec, info, "locked_record", "scan")

        # proposed. Reuse follows systems.Proposed: hour alignment, snapshot-version
        # token, and per-partition version keys. Kafka is still timed; it is not the reuse key
        # when ctx["versions"] is set (those arrays come from engine.install).
        versions = ctx.get("versions")
        if not S.hour_aligned(spec):
            info.update(strategy="unsupported", reason="non-hour-aligned boundary",
                        read_s=0.0, digest_agg_s=0.0, kafka_s=0.0, rows_scanned=0, bytes=0)
            return cat([]), info
        paths = ctx["paths"]
        held = S.dependency_token(self.last[1].dests, versions) if self.last is not None and versions is not None else None
        if (self.last and self.last[0] == T and S.is_refinement(spec, self.last[1])
                and held is not None and held == self.last_token):
            r = S.apply_spec_filter(self.last[2], spec, di_of)
            self.last = (T, spec, r)
            self.last_token = S.dependency_token(spec.dests, versions)
            info.update(strategy="narrow_prior_residue", read_s=0.0, digest_agg_s=0.0, kafka_s=0.0,
                        rows_scanned=0, bytes=0, reused_partitions=0)
            return r, info
        t_k = time.perf_counter()
        changed = ctx["changed"]()          # consumes the Kafka offset range for this snapshot (timed)
        info["kafka_s"] = time.perf_counter() - t_k
        info["kafka_records"] = changed.pop("_records", 0)
        info["digest_s"] = info["open_window_s"] = 0.0
        lim_h = int(math.floor(T - spec.bound))
        parts, reused = [], 0
        for dn in spec.dests:
            closed = [p for p in range(spec.h0 * G.SHARDS, min(spec.h1, lim_h) * G.SHARDS)]
            stale = []
            for p in closed:
                hit = self._cached_partition(dn, p, versions, changed)
                if hit is not None:
                    parts.append(hit)
                    reused += 1
                else:
                    stale.append(p)
            open_h = (max(spec.h0, lim_h), spec.h1) if lim_h < spec.h1 else None
            stale_rows = int(ctx["counts"]["billing"][stale].sum()) if stale else 0
            digest_min = ctx.get("digest_min_rows", S.DIGEST_MIN_ROWS)
            if stale and (stale_rows < digest_min or self.name == "proposed_record"):
                # Small changed set: one record-level job over the changed closed partitions plus the open window.
                pids = list(stale) + ([p for p in range(open_h[0] * G.SHARDS, open_h[1] * G.SHARDS)] if open_h else [])
                hrs = (min(pids) // G.SHARDS, max(pids) // G.SHARDS + 1)
                if len(stale) == len(closed):
                    pids = None
                pdf, scanned, moved = faithful_record(
                    spark, paths["billing"], paths[dn], ctx["tf"][dn], T, spec.bound,
                    hours=hrs, pids=pids, timers=info)
                info["rows_scanned"] += scanned
                info["bytes"] += moved
                r = to_residue(pdf, di_of[dn])
                in_open = r["pid"] >= open_h[0] * G.SHARDS if open_h else np.zeros(len(r["pid"]), bool)
                parts.append({k: v[in_open] for k, v in r.items()})
                r = {k: v[~in_open] for k, v in r.items()}
                order = np.argsort(r["pid"], kind="stable")
                sp = r["pid"][order]
                for p in stale:
                    a, b = np.searchsorted(sp, p), np.searchsorted(sp, p, side="right")
                    piece = {k: v[order[a:b]] for k, v in r.items()}
                    self._store_partition(dn, p, piece, versions)
                    parts.append(piece)
                info["record_path"] = info.get("record_path", 0) + 1
                continue
            if stale:
                hrs = (min(stale) // G.SHARDS, max(stale) // G.SHARDS + 1)
                pids = stale if len(stale) < len(closed) else None
                t_d = time.perf_counter()
                res, nbad = digest_compare(spark, paths["billing"], paths[dn], ctx["tf"][dn], hrs, T, spec.bound,
                                           ctx["counts"]["billing"], pids, timers=info)
                info["digest_bad_buckets"] += nbad
                info["digest_s"] += time.perf_counter() - t_d
                r = to_residue(res, di_of[dn])
                order = np.argsort(r["pid"], kind="stable")
                sp = r["pid"][order]
                for p in stale:
                    a, b = np.searchsorted(sp, p), np.searchsorted(sp, p, side="right")
                    piece = {k: v[order[a:b]] for k, v in r.items()}
                    self._store_partition(dn, p, piece, versions)
                    parts.append(piece)
            if lim_h < spec.h1:
                t_o = time.perf_counter()
                pdf, scanned, moved = faithful_record(
                    spark, paths["billing"], paths[dn], ctx["tf"][dn], T, spec.bound,
                    hours=(max(spec.h0, lim_h), spec.h1), timers=info)
                parts.append(to_residue(pdf, di_of[dn]))
                info["rows_scanned"] += scanned
                info["bytes"] += moved
                info["open_window_s"] += time.perf_counter() - t_o
        info["reused_partitions"] = reused
        # digest_s is set only when digest_compare ran. A reused closed set plus an open-window
        # record scan is a record turn, including for proposed_record.
        base = "digest" if info.get("digest_s", 0) else "record"
        info["strategy"] = base + ("+reuse" if reused else "")
        r = S.apply_spec_filter(cat(parts), spec, di_of)
        # The partition cache above stores the pre-guard slice. The returned residue
        # is the assembled slice after drift_guard, never a cached piece by itself.
        info["guard_s"] = 0.0
        info["probe_bytes"] = 0
        info["key_probes"] = 0
        t_g = time.perf_counter()
        if versions is not None and "billing" in E.STORES:
            r, gacct = S.drift_guard(r, spec, _GuardCtx(T, di_of))
            info["index_rows"] = gacct["index_rows"]
            if gacct["drift_destinations"]:
                self.cache = {k: v for k, v in self.cache.items()
                              if k[0] not in gacct["drift_destinations"]}
            info["key_rematched"] = int(gacct["rematched"])
            info["probe_bytes"] = int(gacct["probe_bytes"])
            info["key_probes"] = int(gacct["key_probes"])
            info["bytes"] = int(info.get("bytes", 0)) + int(gacct["bytes_transferred"])
        else:
            info["key_rematched"] = 0
            info["drift_guard"] = "not_installed"
        info["guard_s"] = time.perf_counter() - t_g
        self.last = (T, spec, r)
        self.last_token = S.dependency_token(spec.dests, versions) if versions is not None else None
        return r, info

    def _cached_partition(self, dn, p, versions, changed):
        e = self.cache.get((dn, p))
        if e is None:
            return None
        if versions is not None:
            if e[0] == int(versions["billing"][p]) and e[1] == int(versions[dn][p]):
                return e[2]
            return None
        if p not in changed.get("billing", ()) and p not in changed.get(dn, ()):
            return e[2]
        return None

    def _store_partition(self, dn, p, piece, versions):
        if versions is None:
            self.cache[(dn, p)] = (None, None, piece)
        else:
            self.cache[(dn, p)] = (int(versions["billing"][p]), int(versions[dn][p]), piece)


def script(T, dests, k):
    h1 = int(T)
    h0 = h1 - G.HISTORY_HOURS
    amin = THRESHOLDS[k % len(THRESHOLDS)]
    return [("t1_reconcile", S.Spec(dests=tuple(dests), h0=h0, h1=h1)),
            ("t2_amount", S.Spec(dests=tuple(dests), h0=h0, h1=h1, amount_min=amin)),
            ("t4_narrow", S.Spec(dests=("settlement",), h0=h1 - 72, h1=h1, amount_min=amin)),
            ("t5_new_delay", S.Spec(dests=("settlement",), h0=h0, h1=h1, bound=12.0))]



E2_ARMS = (
    "full_batch", "conv_locked", "proposed", "proposed_record", "always_rerun", "mv_full_refresh",
)
E2_TURNS = (
    "t1_initial", "t2_narrow_amount", "t3_narrow_dest", "t4_delay_bound",
    "t5_after_update", "t6_narrow_hours", "t7_tighter_bound",
)


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _hash_files(root, files):
    h = hashlib.sha256()
    for path in files:
        rel = os.path.relpath(path, root).encode()
        h.update(rel + b"\0")
        with open(path, "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def source_files(root=None):
    root = root or os.path.dirname(os.path.abspath(__file__))
    files = [os.path.join(root, "spark_recon.py"), os.path.join(root, "spark_e2.py")]
    recon = os.path.join(root, "recon")
    for dirpath, _, names in os.walk(recon):
        for name in names:
            if name.endswith(".py"):
                files.append(os.path.join(dirpath, name))
    return sorted(set(files))


def code_sha256(root=None):
    """Hash of the driver and the recon package, so a completion names the sources that ran."""
    root = root or os.path.dirname(os.path.abspath(__file__))
    return _hash_files(root, source_files(root))


def bundle_files(root=None):
    """Sources plus run_perf.py plus the JARs the driver puts on the classpath."""
    root = root or os.path.dirname(os.path.abspath(__file__))
    files = source_files(root)
    extra = os.path.join(root, "run_perf.py")
    if os.path.isfile(extra):
        files.append(extra)
    jar_dir = os.path.join(root, "tools", "jars")
    if os.path.isdir(jar_dir):
        for name in os.listdir(jar_dir):
            if name.endswith(".jar"):
                files.append(os.path.join(jar_dir, name))
    return sorted(set(files))


def bundle_sha256(root=None):
    root = root or os.path.dirname(os.path.abspath(__file__))
    return _hash_files(root, bundle_files(root))


def _json_default(obj):
    if isinstance(obj, (np.floating, np.integer)):
        return obj.item()
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"not serializable: {type(obj)}")


def write_atomic(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, default=_json_default)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def cdc_events(W, T_prev, T):
    src = W.src
    pid_all = src["hour"].astype(np.int64) * G.SHARDS + src["shard"]
    rows = {"billing": np.nonzero((src["hour"] >= T_prev) & (src["hour"] < T))[0]}
    for d in W.dests:
        rows[d.name] = np.nonzero(W.eligible & (d.arrival > T_prev) & (d.arrival <= T))[0]
    out = []
    for name, idx in rows.items():
        for i in idx:
            out.append({"T": int(T), "system": name, "pid": int(pid_all[i]),
                        "txn_id": int(src["txn_id"][i])})
    return out


def build_manifest(root, meta, files, counts, cdc_name):
    body = dict(meta)
    body["files"] = files
    body["counts"] = counts
    body["cdc"] = cdc_name
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(raw).hexdigest()
    body["manifest_sha256"] = digest
    return body, digest


def list_parquet(root):
    found = []
    for dirpath, _, names in os.walk(root):
        for name in names:
            if name.endswith(".parquet"):
                found.append(os.path.join(dirpath, name))
    return sorted(found)


def manifest_from_tree(root, meta, counts, cdc_path):
    files = []
    for path in list_parquet(root):
        rel = os.path.relpath(path, root)
        files.append({"path": rel, "bytes": os.path.getsize(path), "sha256": _sha256_file(path)})
    cdc_name = os.path.relpath(cdc_path, root)
    files_sorted = sorted(files, key=lambda r: r["path"])
    return build_manifest(root, meta, files_sorted, counts, cdc_name)


def verify_manifest(root, manifest):
    """Re-hash every listed file. Refuse if the tree has extras or mismatches."""
    listed = {row["path"]: row for row in manifest["files"]}
    on_disk = [os.path.relpath(p, root) for p in list_parquet(root)]
    missing = sorted(set(listed) - set(on_disk))
    extra = sorted(set(on_disk) - set(listed))
    bad = []
    if missing or extra:
        bad.append(f"path set mismatch missing={missing[:5]} extra={extra[:5]}")
    for rel, row in sorted(listed.items()):
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            bad.append(rel + " missing")
            continue
        size = os.path.getsize(path)
        digest = _sha256_file(path)
        if size != row["bytes"] or digest != row["sha256"]:
            bad.append(rel)
    cdc = os.path.join(root, manifest["cdc"])
    if not os.path.isfile(cdc):
        bad.append("cdc missing")
    elif manifest.get("cdc_sha256") and _sha256_file(cdc) != manifest["cdc_sha256"]:
        bad.append("cdc hash")
    if bad:
        raise SystemExit("manifest verify failed: " + "; ".join(bad[:8]))
    check = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    raw = json.dumps(check, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != manifest.get("manifest_sha256"):
        raise SystemExit(f"manifest hash mismatch computed={digest} recorded={manifest.get('manifest_sha256')}")
    return digest


def load_workload(a):
    sessions = a.sessions
    if a.n:
        nd = a.dests or 2
        return G.generate(a.n, nd, seed=a.seed, sessions=sessions), a.n, nd
    n, nd = WORKLOADS[a.workload]
    nd = a.dests or nd
    return make_workload(a.workload, nd, a.seed, sessions), n, nd


def fresh_reference(W, sessions):
    """Emulator always-rerun residues, copied, before any Spark JVM starts."""
    E.TF.clear()
    E.TF.update({d.name: d.tf for d in W.dests})
    arm = AlwaysRerun()
    prev = None
    out = {}
    ctx_mp = mp.get_context("fork")
    for k in range(sessions):
        T = W.t0 + k
        snap = W.build_snapshot(T)
        changed = W.changed_pids(T - 1, T) if k else None
        prev = {name: st for name, st in E.install(snap, W.n_pid, prev, changed).items()}
        del snap
        pool = ctx_mp.Pool(2)
        try:
            pool.map(int, range(2))
            ctx = S.Ctx(pool, 2, T, W)
            for turn, spec, _kind in e2_session_script(k, T, W.dest_names()):
                res, _acct, _info = arm.turn(spec, ctx)
                out[(k, turn)] = {key: np.array(val, copy=True) for key, val in res.items()}
        finally:
            pool.close()
            pool.join()
    return out


def residue_examples(arm_res, fresh, limit=3):
    ag = compare_residues(arm_res, fresh)
    examples = {"only_arm": [], "only_fresh": []}
    if ag["agree_fresh"]:
        return ag, examples
    a, b = pack_residue(arm_res), pack_residue(fresh)

    def pack_row(rec):
        return {name: int(rec[name]) for name in a.dtype.names}

    i = j = 0
    while i < len(a) or j < len(b):
        if i < len(a) and j < len(b) and a[i] == b[j]:
            i += 1
            j += 1
        elif j >= len(b) or (i < len(a) and _before(a[i], b[j])):
            if len(examples["only_arm"]) < limit:
                examples["only_arm"].append(pack_row(a[i]))
            i += 1
        else:
            if len(examples["only_fresh"]) < limit:
                examples["only_fresh"].append(pack_row(b[j]))
            j += 1
        if len(examples["only_arm"]) >= limit and len(examples["only_fresh"]) >= limit and i < len(a) and j < len(b):
            # Keep walking so counts stay in compare_residues; examples are capped.
            break
    return ag, examples


def corrupt_residue(res):
    out = {k: np.array(v, copy=True) for k, v in res.items()}
    if len(out["txn_id"]):
        out["txn_id"][0] = int(out["txn_id"][0]) + 10**12
    else:
        out = {k: np.zeros(1, v.dtype) for k, v in out.items()}
        out["txn_id"][0] = 1
        out["cls"][0] = 1
    return out


def rotated_arms(names, seed):
    i = seed % len(names)
    return list(names[i:]) + list(names[:i])


def make_spark(run_id, arm, executors, ui_port):
    active = SparkSession.getActiveSession()
    if active is not None:
        active.stop()
    SparkSession._instantiatedSession = None
    from pyspark import SparkContext
    SparkContext._active_spark_context = None
    # A bare "python3" must not be abspath'd against the driver's cwd
    # (/opt/recon/app/python3). Prefer the absolute interpreter from the shared runtime file.
    py = os.environ.get("RECON_PYTHON") or os.environ.get("PYSPARK_PYTHON") or sys.executable
    if os.path.isabs(py):
        py = os.path.abspath(py)
    else:
        py = shutil.which(py) or py
    os.environ["PYSPARK_PYTHON"] = py
    exec_cores = int(os.environ.get("SPARK_EXECUTOR_CORES", "2"))
    master = spark_master()
    local = master.startswith("local")
    if local:
        os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    # Local reads stay on small heaps. A cluster timed run uses the spec sizes unless overridden.
    exec_mem = os.environ.get("SPARK_EXECUTOR_MEMORY", "2g" if local else "20g")
    drv_mem = os.environ.get("SPARK_DRIVER_MEMORY", "4g" if local else "12g")
    parts = max(8, 2 * exec_cores * (1 if local else executors))
    builder = (SparkSession.builder.appName(f"recon-{run_id}-{arm}").master(master)
               .config("spark.jars", JARS)
               .config("spark.executor.cores", str(exec_cores))
               .config("spark.executor.memory", exec_mem)
               .config("spark.pyspark.python", py)
               .config("spark.executorEnv.PYSPARK_PYTHON", py)
               .config("spark.sql.execution.arrow.pyspark.enabled", "true")
               .config("spark.driver.memory", drv_mem)
               .config("spark.sql.shuffle.partitions", str(parts))
               .config("spark.sql.adaptive.enabled", "true")
               .config("spark.sql.parquet.pushdown.inFilterThreshold", "100000")
               .config("spark.ui.retainedJobs", "2000").config("spark.ui.retainedStages", "4000")
               .config("spark.sql.ui.retainedExecutions", "2000")
               .config("spark.ui.port", str(ui_port))
               .config("spark.ui.showConsoleProgress", "false"))
    if not master.startswith("local"):
        builder = builder.config("spark.cores.max", str(exec_cores * executors))
    if os.environ.get("SPARK_DRIVER_HOST"):
        builder = (builder.config("spark.driver.host", os.environ["SPARK_DRIVER_HOST"])
                   .config("spark.driver.bindAddress", "0.0.0.0"))
    if os.environ.get("PYTHONPATH"):
        builder = builder.config("spark.executorEnv.PYTHONPATH", os.environ["PYTHONPATH"])
    spark = builder.getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def live_executors(spark):
    master = spark.sparkContext.master
    if master.startswith("local"):
        return int(spark.sparkContext.defaultParallelism), "local"
    ids = list(spark.sparkContext._jsc.sc().getExecutorMemoryStatus().keys())
    return max(0, len(ids) - 1), "cluster"


def preflight_read(spark, parquet_dir, expect_hosts, timeout_s):
    """Wait for workers, then require every expected host to open a Parquet row."""
    import socket
    need = len(expect_hosts) if expect_hosts else 1
    deadline = time.time() + timeout_s
    alive, kind = 0, "local"
    while True:
        alive, kind = live_executors(spark)
        if kind == "local" or alive >= need:
            break
        if time.time() >= deadline:
            raise SystemExit(f"preflight timed out waiting for {need} workers, saw {alive}")
        time.sleep(2)

    def _probe(iterator):
        n = 0
        for _row in iterator:
            n += 1
            if n >= 1:
                break
        if n:
            yield socket.gethostname()

    df = spark.read.parquet(parquet_dir)
    hosts = sorted({h for h in df.rdd.mapPartitions(_probe).collect()})
    print(f"PREFLIGHT kind={kind} executors={alive} hosts_read={hosts}", flush=True)
    if not hosts:
        raise SystemExit("preflight read no rows")
    if expect_hosts:
        missing = [h for h in expect_hosts if h not in hosts]
        if missing:
            raise SystemExit(f"preflight hosts did not read data: {missing} saw={hosts}")
    elif kind == "cluster" and alive < 4:
        raise SystemExit(f"preflight saw {alive} executors, want 4")
    return hosts


def memory_changed(cdc_path, T, names):
    memo = {}

    def changed(T=T, names=names):
        if memo:
            return {**{n: set(v) for n, v in memo.items() if n != "_records"}, "_records": 0}
        out = {"_records": 0, **{n: set() for n in names}}
        with open(cdc_path) as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                if int(rec["T"]) == int(T) and rec["system"] in out:
                    out[rec["system"]].add(int(rec["pid"]))
                    out["_records"] += 1
        memo.update(out)
        return out

    return changed


def kafka_changed(topics, start, end):
    if not isinstance(topics, dict) or not isinstance(start, dict) or not isinstance(end, dict):
        raise SystemExit("kafka CDC offsets are missing")
    memo = {}

    def changed(start=start, end=end):
        if memo:
            return {**{n: set(v) for n, v in memo.items() if n != "_records"}, "_records": 0}
        out = {"_records": 0, **{name: set() for name in topics}}
        by_topic = {topic: name for name, topic in topics.items()}
        c = KafkaConsumer(bootstrap_servers=BOOTSTRAP, enable_auto_commit=False)
        tps = []
        try:
            for topic in topics.values():
                end_parts = end.get(topic) or {}
                start_parts = start.get(topic) or {}
                if not isinstance(end_parts, dict) or not isinstance(start_parts, dict):
                    raise SystemExit(f"kafka CDC offsets for {topic} are missing")
                for p, end_off in end_parts.items():
                    if end_off is None:
                        raise SystemExit(f"kafka CDC end offset for {topic} {p} is missing")
                    start_off = start_parts.get(p, 0)
                    if start_off is None:
                        start_off = 0
                    if int(end_off) > int(start_off):
                        tps.append(TopicPartition(topic, int(p)))
            if tps:
                c.assign(tps)
                for tp in tps:
                    start_parts = start.get(tp.topic) or {}
                    seek_at = start_parts.get(str(tp.partition), 0)
                    if seek_at is None:
                        seek_at = 0
                    c.seek(tp, int(seek_at))
                remaining = {}
                for tp in tps:
                    end_off = (end.get(tp.topic) or {}).get(str(tp.partition))
                    if end_off is None:
                        raise SystemExit(f"kafka CDC end offset for {tp.topic} {tp.partition} is missing")
                    remaining[tp] = int(end_off)
                while remaining:
                    for tp, msgs in c.poll(timeout_ms=1000, max_records=100000).items():
                        for m in msgs:
                            if tp in remaining and m.offset < remaining[tp]:
                                out[by_topic[tp.topic]].add(json.loads(m.value)["pid"])
                                out["_records"] += 1
                        if tp in remaining and c.position(tp) >= remaining[tp]:
                            del remaining[tp]
        finally:
            c.close()
        memo.update(out)
        print(f"KAFKA_CONSUME records={out['_records']} topics={','.join(sorted(topics))}", flush=True)
        return out

    return changed


def ensure_topics(topic_names):
    adm = KafkaAdminClient(bootstrap_servers=BOOTSTRAP, request_timeout_ms=15000)
    have = set(adm.list_topics())
    todo = [NewTopic(t, num_partitions=8, replication_factor=1) for t in topic_names if t not in have]
    if todo:
        adm.create_topics(todo)
    adm.close()


def paths_and_counts(root, manifest, T, names):
    paths = {name: os.path.join(root, f"T{int(T)}", name) for name in names}
    for name, path in paths.items():
        if not os.path.isdir(path):
            raise SystemExit(f"staged snapshot missing: {path}")
    bucket = manifest["counts"][str(int(T))]
    counts = {name: np.asarray(bucket[name], dtype=np.int64) for name in names}
    return paths, counts


def drop_os_cache():
    """Drop this process's node page cache, outside any turn timer.

    Linux uses drop_caches. macOS has no equivalent the driver can call, so
    the row records a skip. On the cluster, E8_CACHE_DROP_HOOK drops every
    VM and its stdout replaces this single-node result.
    """
    if sys.platform == "darwin":
        return "skipped_macos"
    if not sys.platform.startswith("linux"):
        return "skipped_unknown"
    proc = subprocess.run(
        ["bash", "-lc", "sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null"],
        check=False,
    )
    return "dropped" if proc.returncode == 0 else "drop_failed"


def cache_drop_record():
    """Per-host drop results when the cluster hook is set, otherwise this node only."""
    hook = os.environ.get("E8_CACHE_DROP_HOOK", "")
    if not hook:
        return drop_os_cache()
    proc = subprocess.run([hook], check=False, capture_output=True, text=True, timeout=180)
    results = proc.stdout.split()
    expected = {"e8-m=dropped"} | {
        f"{host}=dropped" for host in os.environ["E8_EXECUTOR_HOSTS"].split(",")
    }
    if proc.returncode != 0 or len(results) != len(expected) or set(results) != expected:
        raise RuntimeError(f"incomplete cluster cache drop: rc={proc.returncode}, hosts={results}, "
                           f"stderr={proc.stderr.strip()}")
    return " ".join(sorted(results))


def runtime_facts():
    """Effective settings. spark_master is only present after SPARK_MASTER is set."""
    py = os.environ.get("PYSPARK_PYTHON") or os.environ.get("RECON_PYTHON") or sys.executable
    return {
        "spark_master": os.environ.get("SPARK_MASTER", ""),
        "executor_hosts": os.environ.get("E8_EXECUTOR_HOSTS", ""),
        "python_version": sys.version.split()[0],
        "python_bin": py,
    }


def cache_policy_for(record):
    """Name the drop that this row's os_page_cache value actually is."""
    if record == "skipped_macos":
        return "fresh_spark_session_per_arm+os_page_cache_skipped_macos"
    if record == "skipped_unknown":
        return "fresh_spark_session_per_arm+os_page_cache_skipped_unknown"
    if record == "dropped":
        return "fresh_spark_session_per_arm+drop_os_cache_on_driver_before_each_arm"
    if record == "drop_failed":
        return "fresh_spark_session_per_arm+os_page_cache_drop_failed"
    parts = record.split()
    if parts and all(part.endswith("=dropped") for part in parts):
        return "fresh_spark_session_per_arm+drop_os_cache_on_all_hosts_before_each_arm"
    return "fresh_spark_session_per_arm+os_page_cache_unmatched"


def completion_paths(a, run_id):
    out_dir = a.out_dir
    os.makedirs(out_dir, exist_ok=True)
    stem = f"e8_{run_id}_seed{a.seed}"
    return {
        "jsonl": os.path.join(out_dir, stem + ".jsonl"),
        "completion": os.path.join(out_dir, stem + ".completion.json"),
        "mismatches": os.path.join(out_dir, stem + ".mismatches.json"),
        "log_hint": os.path.join(out_dir, stem + ".driver.log"),
    }


def finish_completion(path, payload):
    write_atomic(path, payload)
    print(f"COMPLETION {payload['status']} {path}", flush=True)


def finalize_completion(a):
    """Write the one completion record from an already-closed JSONL. Used when arms were separate processes."""
    run_id = a.run_id or "finalize"
    a.out_dir = a.out_dir or os.path.join("revision", "infra", "runs", run_id)
    paths_out = completion_paths(a, run_id)
    rows = [json.loads(line) for line in open(paths_out["jsonl"]) if line.strip()]
    keys = [(r["system"], r["session"], r["turn"]) for r in rows]
    mismatches = [r for r in rows if r.get("agree_fresh") is False]
    arms = sorted({r["system"] for r in rows})
    status, reason = "PASSED", None
    if len(keys) != len(set(keys)):
        status, reason = "FAILED", "duplicate_rows"
    elif len(rows) != 42:
        status, reason = "FAILED", f"row_count {len(rows)} != 42"
    elif mismatches:
        status, reason = "FAILED", "residue_mismatch"
    n = int(rows[0]["n"]) if rows else 0
    per_arm = {arm: 0 for arm in arms}
    for r in mismatches:
        per_arm[r["system"]] = per_arm.get(r["system"], 0) + 1
    payload = {
        "run_id": run_id,
        "seed": a.seed,
        "status": status,
        "reason": reason,
        "rows": len(rows),
        "unique_rows": len(set(keys)),
        "expected_rows": 42,
        "jsonl": os.path.abspath(paths_out["jsonl"]),
        "jsonl_sha256": _sha256_file(paths_out["jsonl"]),
        "code_sha256": code_sha256(),
        "arm_order": rows[0].get("arm_order") if rows else [],
        "cache_policy": rows[0].get("cache_policy") if rows else "",
        "os_page_cache": rows[0].get("os_page_cache") if rows else "",
        "spark_master": rows[0].get("spark_master") if rows else "",
        "executor_hosts": rows[0].get("executor_hosts") if rows else "",
        "python_version": rows[0].get("python_version") if rows else "",
        "python_bin": rows[0].get("python_bin") if rows else "",
        "residue_mismatches": per_arm,
        "promote_next_seeds": bool(status == "PASSED" and n >= 10_000_000),
        "benchmark": {
            "workload": rows[0].get("workload") if rows else a.workload,
            "n": n,
            "sessions": a.sessions,
            "e2_script": True,
            "systems": arms,
            "executors": a.executors,
        },
        "budget_note": "The monthly budget is an alert only. It does not stop VMs. $2.20/h is an estimate.",
        "wall_time_is_headline": True,
        "drift_coverage": "default generator does not plant cross-partition drift",
    }
    finish_completion(paths_out["completion"], payload)
    if status != "PASSED":
        raise SystemExit(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workload", default="medium")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--sessions", type=int, default=2)
    ap.add_argument("--executors", type=int, default=4)
    ap.add_argument("--min-executors", type=int, default=0)
    ap.add_argument("--systems", default=",".join(E2_ARMS))
    ap.add_argument("--e2-script", action="store_true")
    ap.add_argument("--tag", default=None)
    ap.add_argument("--n", type=int, default=0)
    ap.add_argument("--dests", type=int, default=0)
    ap.add_argument("--phase", choices=("generate", "scan-check", "preflight", "run", "fingerprint", "finalize"), default="run")
    ap.add_argument("--parquet-root", default="")
    ap.add_argument("--expect-hosts", default="", help="comma-separated hostnames that must read during preflight")
    ap.add_argument("--worker-timeout", type=int, default=180)
    ap.add_argument("--append-jsonl", action="store_true")
    ap.add_argument("--no-completion", action="store_true")
    ap.add_argument("--cache-note", default="")
    ap.add_argument("--read-existing", action="store_true")
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--cdc", choices=("memory", "kafka"), default="memory")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--inject-mismatch", action="store_true")
    ap.add_argument("--force-fail", action="store_true")
    ap.add_argument("--digest-min-rows", type=int, default=None,
                    help="override the digest planner threshold; default is the paper value")
    ap.add_argument("--rotate-arms", action="store_true", default=True)
    ap.add_argument("--no-rotate-arms", action="store_false", dest="rotate_arms")
    a = ap.parse_args()
    if a.phase == "fingerprint":
        print("code_sha256", code_sha256())
        print("bundle_sha256", bundle_sha256())
        return
    if a.phase == "finalize":
        finalize_completion(a)
        return
    if not a.parquet_root:
        raise SystemExit("--parquet-root is required")
    if a.phase == "run" and not a.read_existing:
        raise SystemExit("phase run requires --read-existing so the timed driver does not regenerate or delete Parquet")
    if a.phase == "generate" and a.read_existing:
        raise SystemExit("phase generate writes Parquet; do not pass --read-existing")
    root = os.path.abspath(a.parquet_root)
    manifest_path = a.manifest or os.path.join(root, "manifest.json")
    run_id = a.run_id or f"{a.workload}_s{a.seed}_{int(time.time())}"
    a.out_dir = a.out_dir or os.path.join("revision", "infra", "runs", run_id)
    paths_out = completion_paths(a, run_id)
    code_hash = code_sha256()

    if a.phase == "generate":
        if os.path.isdir(root):
            raise SystemExit(f"refusing to regenerate into existing {root}")
        os.makedirs(root)
        W, n, nd = load_workload(a)
        counts = {}
        cdc_path = os.path.join(root, "cdc.jsonl")
        topics = {s: f"cdc.{run_id}.{s}" for s in ["billing"] + W.dest_names()}
        producer = None
        if a.cdc == "kafka":
            ensure_topics(topics.values())
            producer = KafkaProducer(bootstrap_servers=BOOTSTRAP, linger_ms=20, batch_size=1 << 20, acks=1)
        kafka_offsets = {}
        with open(cdc_path, "w") as cdc_f:
            for k in range(a.sessions):
                T = W.t0 + k
                _paths, cnt = export_snapshot(W, T, root)
                counts[str(int(T))] = {name: cnt[name].astype(int).tolist() for name in cnt}
                if k == 0:
                    continue
                events = cdc_events(W, T - 1, T)
                for ev in events:
                    cdc_f.write(json.dumps(ev) + "\n")
                if producer is not None:
                    start = end_offsets(topics.values())
                    publish_cdc(W, T - 1, T, producer, topics)
                    end = end_offsets(topics.values())
                    kafka_offsets[str(int(T))] = {"start": start, "end": end, "topics": topics}
        if producer is not None:
            producer.flush()
            producer.close()
        meta = {"seed": a.seed, "workload": a.workload, "n": int(W.n), "dests": nd,
                "sessions": a.sessions, "kafka_offsets": kafka_offsets, "run_id": run_id}
        manifest, _digest = manifest_from_tree(root, meta, counts, cdc_path)
        manifest.pop("manifest_sha256", None)
        manifest["cdc_sha256"] = _sha256_file(cdc_path)
        raw = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
        digest = hashlib.sha256(raw).hexdigest()
        manifest["manifest_sha256"] = digest
        write_atomic(manifest_path, manifest)
        print(f"WORKLOAD workload={a.workload} n={int(W.n)} dests={nd} systems={nd + 1}", flush=True)
        print(f"GENERATED {root} manifest={digest} files={len(manifest['files'])}", flush=True)
        return

    manifest = json.load(open(manifest_path))
    digest = verify_manifest(root, manifest)
    W, n, nd = load_workload(a)
    print(f"WORKLOAD workload={a.workload} n={int(W.n)} dests={nd} systems={nd + 1}", flush=True)
    if int(W.n) != int(manifest["n"]) or int(a.seed) != int(manifest["seed"]):
        raise SystemExit("workload does not match the staged manifest")
    if int(a.sessions) != int(manifest["sessions"]):
        raise SystemExit("sessions do not match the staged manifest")

    if a.phase == "scan-check":
        spark = make_spark(run_id, "scan", a.executors, 4040)
        try:
            alive, kind = live_executors(spark)
            need = a.min_executors or a.executors
            billing = None
            for row in manifest["files"]:
                if "/billing/" in row["path"].replace("\\", "/"):
                    billing = os.path.join(root, row["path"])
                    break
            if billing is None:
                raise SystemExit("no billing parquet in the manifest")
            parent = os.path.dirname(os.path.dirname(billing))
            scanned = int(spark.read.parquet(parent).count())
            print(f"SCAN_CHECK executors={alive} kind={kind} need={need} rows={scanned}", flush=True)
            if kind == "cluster" and alive < need:
                raise SystemExit(f"need {need} executors, found {alive}")
            if kind == "local" and need > spark.sparkContext.defaultParallelism and os.environ.get("E8_REQUIRE_CLUSTER") == "1":
                raise SystemExit("scan-check wanted a cluster")
            if scanned <= 0:
                raise SystemExit("scan returned no rows")
        finally:
            spark.stop()
        return

    if a.phase == "preflight":
        expect = [h for h in a.expect_hosts.split(",") if h]
        billing = None
        for row in manifest["files"]:
            if "/billing/" in row["path"].replace("\\", "/"):
                billing = os.path.join(root, row["path"])
                break
        if billing is None:
            raise SystemExit("preflight: no billing parquet in the manifest")
        parent = os.path.dirname(os.path.dirname(billing))
        spark = make_spark(run_id, "preflight", a.executors, 4030)
        try:
            hosts = preflight_read(spark, parent, expect, a.worker_timeout)
        finally:
            spark.stop()
        print(f"PREFLIGHT_OK hosts={hosts}", flush=True)
        return

    names = ["billing"] + list(W.dest_names())
    arms = [s for s in a.systems.split(",") if s]
    if a.rotate_arms:
        arms = rotated_arms(arms, a.seed)
    cluster_benchmark = bool(os.environ.get("E8_CACHE_DROP_HOOK"))
    cache_policy = "pending"
    os_cache = a.cache_note or "pending"
    fresh = fresh_reference(W, a.sessions) if a.e2_script else {}
    rows = []
    mismatches = []
    injected = False
    status = "FAILED"
    reason = None
    try:
        for arm_pos, arm_name in enumerate(arms):
            # Outside wall_s. Follow-up turns in this arm keep the warm SparkSession and the residue cache.
            spark = make_spark(run_id, arm_name, a.executors, 4050 + arm_pos)
            try:
                metrics = Metrics(spark)
                observed_workers = metrics.wait_for_workers(a.worker_timeout) if cluster_benchmark else ""
                os_cache = cache_drop_record() if cluster_benchmark else (a.cache_note or cache_drop_record())
                cache_policy = cache_policy_for(os_cache)
                sysm = SparkSystem(arm_name)
                prev_stores = None
                E.TF.clear()
                E.TF.update({d.name: d.tf for d in W.dests})
                for k in range(a.sessions):
                    T = W.t0 + k
                    paths, counts = paths_and_counts(root, manifest, T, names)
                    snap = W.build_snapshot(T)
                    changed_ver = W.changed_pids(T - 1, T) if k else None
                    prev_stores = {nm: st for nm, st in E.install(snap, W.n_pid, prev_stores, changed_ver).items()}
                    del snap
                    if a.cdc == "memory":
                        changed = memory_changed(os.path.join(root, manifest["cdc"]), T, names)
                    else:
                        offsets = manifest.get("kafka_offsets")
                        if offsets is None:
                            offsets = {}
                        if not isinstance(offsets, dict):
                            raise SystemExit("kafka CDC offsets are missing")
                        off = offsets.get(str(int(T)))
                        # Session 0 has no prior snapshot, so generate stores no offsets for it.
                        # The consume call must stay in the else. It used to run for session 0 too,
                        # and off["topics"] then crashed because off is None.
                        if k == 0:
                            print(f"KAFKA_OFFSETS session={k} T={int(T)} path=no_offsets", flush=True)
                            changed = lambda names=tuple(names): {"_records": 0, **{nm: set() for nm in names}}
                        elif (
                            not isinstance(off, dict)
                            or off.get("topics") is None
                            or off.get("start") is None
                            or off.get("end") is None
                        ):
                            raise SystemExit("kafka CDC requested but manifest has no offsets for this snapshot")
                        else:
                            print(f"KAFKA_OFFSETS session={k} T={int(T)} path=consume", flush=True)
                            changed = kafka_changed(off["topics"], off["start"], off["end"])
                    ctx = dict(W=W, T=T, paths=paths, counts=counts,
                               dest_index={d: i for i, d in enumerate(W.dest_names())},
                               tf={d.name: d.tf for d in W.dests}, changed=changed,
                               versions={nm: st.version for nm, st in prev_stores.items()},
                               digest_min_rows=(a.digest_min_rows if a.digest_min_rows is not None else S.DIGEST_MIN_ROWS))
                    if a.e2_script:
                        turns = [(tn, sp) for tn, sp, _k in e2_session_script(k, T, W.dest_names())]
                    else:
                        turns = script(T, W.dest_names(), k)
                    for turn, spec in turns:
                        if type(spec.h0) is not int or type(spec.h1) is not int:
                            if isinstance(spec.h0, np.integer) and isinstance(spec.h1, np.integer):
                                spec = S.Spec(dests=spec.dests, h0=int(spec.h0), h1=int(spec.h1),
                                              bound=spec.bound, amount_min=spec.amount_min,
                                              group_by=spec.group_by)
                        gid = f"{run_id}-{arm_name}-{k}-{turn}"
                        spark.sparkContext.setJobGroup(gid, gid)
                        t0 = time.perf_counter()
                        res, info = sysm.turn(spark, ctx, spec)
                        wall = time.perf_counter() - t0
                        met = metrics.for_group(gid)
                        overlap = set(info) & set(met)
                        if overlap:
                            raise SystemExit(f"duplicate row fields {sorted(overlap)}")
                        compared = res
                        if a.inject_mismatch and not injected:
                            compared = corrupt_residue(res)
                            injected = True
                        if a.e2_script:
                            ag, examples = residue_examples(compared, fresh[(k, turn)])
                        else:
                            ag, examples = {"agree_fresh": None, "n_only_arm": None, "n_only_fresh": None,
                                            "n_result": None, "n_fresh": None}, {"only_arm": [], "only_fresh": []}
                        sc = SC.score(res, SC.truth_for_spec(W, spec, T, ctx["dest_index"]))
                        row = dict(
                            run_id=run_id, workload=a.workload, tag=a.tag, seed=a.seed, n=int(W.n),
                            n_dests=int(nd), systems=nd + 1, executors=a.executors, session=k, T=T, system=arm_name,
                            turn=turn, arm_position=arm_pos, arm_order=list(arms),
                            cache_policy=cache_policy, os_page_cache=os_cache, wall_s=wall,
                            **runtime_facts(), observed_executor_hosts=observed_workers,
                            **info, **met,
                            agree_fresh=ag["agree_fresh"], n_only_arm=ag["n_only_arm"],
                            n_only_fresh=ag["n_only_fresh"], n_result=ag["n_result"], n_fresh=ag["n_fresh"],
                            cls_precision=sc["cls_precision"], cls_recall=sc["cls_recall"], cls_f1=sc["cls_f1"],
                            false_missing=sc["false_missing"], n_findings=sc["n_findings"], n_truth=sc["n_truth"],
                        )
                        rows.append(row)
                        if ag["agree_fresh"] is False:
                            mismatches.append(dict(system=arm_name, session=k, turn=turn,
                                                   n_only_arm=ag["n_only_arm"], n_only_fresh=ag["n_only_fresh"],
                                                   examples=examples))
                        sh = met["shuffle_s"]
                        sh_txt = "missing" if sh is None else f"{sh:.3f}s"
                        print(f"  {arm_name:16s} {turn:20s} {str(info.get('strategy')):28s} "
                              f"wall={wall:7.2f}s shuffle_write={sh_txt} agree={ag['agree_fresh']}", flush=True)
                        if a.force_fail and len(rows) == 1:
                            raise RuntimeError("forced failure")
            finally:
                spark.stop()
        keys = [(r["system"], r["session"], r["turn"]) for r in rows]
        unique = len(keys) == len(set(keys))
        expected = len(arms) * sum(len(e2_session_script(k, W.t0 + k, W.dest_names())) for k in range(a.sessions)) if a.e2_script else None
        bad_agree = [m for m in mismatches]
        if not unique:
            status, reason = "FAILED", "duplicate_rows"
        elif a.e2_script and len(rows) != expected:
            status, reason = "FAILED", f"row_count {len(rows)} != {expected}"
        elif bad_agree:
            status, reason = "FAILED", "residue_mismatch"
        else:
            status, reason = "PASSED", None
    except Exception as exc:
        status, reason = "FAILED", f"{type(exc).__name__}: {exc}"
        traceback.print_exc()
        print(f"RUN_FAILED {reason}", flush=True)
    mode = "a" if a.append_jsonl else "w"
    with open(paths_out["jsonl"], mode) as f:
        for row in rows:
            f.write(json.dumps(row, default=_json_default) + "\n")
        f.flush()
        os.fsync(f.fileno())
    write_atomic(paths_out["mismatches"], {"run_id": run_id, "seed": a.seed, "mismatches": mismatches})
    jsonl_hash = _sha256_file(paths_out["jsonl"])
    per_arm = {arm: 0 for arm in arms}
    for m in mismatches:
        per_arm[m["system"]] = per_arm.get(m["system"], 0) + 1
    promote = bool(status == "PASSED" and int(W.n) >= 10_000_000 and a.e2_script and not mismatches)
    payload = {
        "run_id": run_id,
        "seed": a.seed,
        "status": status,
        "reason": reason,
        "rows": len(rows),
        "unique_rows": len({(r["system"], r["session"], r["turn"]) for r in rows}),
        "expected_rows": (len(arms) * 7 if a.e2_script and a.sessions == 2 else None),
        "jsonl": os.path.abspath(paths_out["jsonl"]),
        "jsonl_sha256": jsonl_hash,
        "mismatches": os.path.abspath(paths_out["mismatches"]),
        "code_sha256": code_hash,
        "manifest": os.path.abspath(manifest_path),
        "manifest_sha256": digest,
        "arm_order": arms,
        "cache_policy": cache_policy,
        "os_page_cache": os_cache,
        **runtime_facts(),
        "residue_mismatches": per_arm,
        "promote_next_seeds": promote,
        "benchmark": {
            "workload": a.workload,
            "n": int(W.n),
            "n_dests": int(nd),
            "sessions": a.sessions,
            "e2_script": bool(a.e2_script),
            "systems": list(arms),
            "executors": a.executors,
            "cdc": a.cdc,
        },
        "budget_note": "The monthly budget is an alert only. It does not stop VMs. $2.20/h is an estimate.",
        "wall_time_is_headline": True,
        "drift_coverage": "default generator does not plant cross-partition drift",
    }
    if a.no_completion:
        print(f"ARM_DONE status={status} rows={len(rows)}", flush=True)
        if status != "PASSED":
            raise SystemExit(2)
        return
    finish_completion(paths_out["completion"], payload)
    if status != "PASSED":
        raise SystemExit(2)
    # Re-read the hash so the completion cannot claim a file we did not just write.
    if _sha256_file(paths_out["jsonl"]) != jsonl_hash:
        raise SystemExit("jsonl changed after the completion hash was taken")


if __name__ == "__main__":
    main()
