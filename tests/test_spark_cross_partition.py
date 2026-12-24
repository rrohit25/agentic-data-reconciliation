"""Spark local-mode check of the cross-partition duplicate repair.

A local attribute mismatch plus another copy of the same key in a different
hour is one duplicate after drift_guard, the same residue recon.Proposed returns.
The partition cache keeps the pre-guard slice. A later recompute still returns
only the duplicate because the guard runs after assembly.
"""
import os
import shutil
import tempfile

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from pyspark.sql import SparkSession

from recon import engine as E
from recon import gen as G
from recon import systems as S
from tests.fixtures import world as W
from spark_recon import SparkSystem, _GuardCtx, cat, faithful_record, to_residue


def _write_store(root, name, cols):
    pid = (cols["hour"].astype(np.int64) * G.SHARDS + cols["shard"]).astype(np.int32)
    order = np.argsort(pid, kind="stable")
    rest = {k: v[order] for k, v in cols.items() if k != "hour"}
    rest["pid"] = pid[order]
    hours = cols["hour"][order]
    schema = pa.table({k: v[:0] for k, v in rest.items()}).schema
    base = os.path.join(root, f"T{int(W.T)}", name)
    if len(hours) == 0:
        # An empty destination still has a readable partition so digest and record can open it.
        os.makedirs(os.path.join(base, "hour=0"), exist_ok=True)
        pq.write_table(pa.table({k: v for k, v in rest.items()}, schema=schema),
                       os.path.join(base, "hour=0", "part-0.parquet"))
        return base
    for hour in sorted(set(int(h) for h in hours)):
        mask = hours == hour
        os.makedirs(os.path.join(base, f"hour={hour}"), exist_ok=True)
        pq.write_table(pa.table({k: v[mask] for k, v in rest.items()}, schema=schema),
                       os.path.join(base, f"hour={hour}", "part-0.parquet"))
    return base


def _counts(cols, n_pid):
    pid = cols["hour"].astype(np.int64) * G.SHARDS + cols["shard"]
    return np.bincount(pid, minlength=n_pid)


def _classes(res):
    return sorted((int(res["dest"][i]), int(res["txn_id"][i]), int(res["cls"][i]))
                  for i in range(len(res["txn_id"])))


def _full(res):
    """Every stored field. Class equality alone misses a wrong choice of side."""
    names = ("dest", "txn_id", "cls", "pid", "cents", "service", "merchant")
    return sorted(tuple(int(res[name][i]) for name in names) for i in range(len(res["txn_id"])))


def _spark_world(spark, root, billing, dest_rows):
    n_pid = W.install(billing, {"settlement": dest_rows})
    paths = {name: _write_store(root, name, st.cols) for name, st in E.STORES.items()}
    counts = {name: _counts(st.cols, n_pid) for name, st in E.STORES.items()}
    versions = {name: st.version for name, st in E.STORES.items()}

    def changed():
        return {"_records": 0, "billing": set(), "settlement": set()}

    ctx = dict(
        W=None, T=W.T, paths=paths, counts=counts,
        dest_index={"settlement": 0},
        tf={"settlement": E.TF["settlement"]},
        changed=changed, versions=versions, digest_min_rows=1,
    )
    return ctx


def test_digest_noncompleted_matches_record_and_recon():
    """A closed ineligible source key is not MISSING. A matched one is UNRESOLVED.

    The destination copy uses different cents, service, merchant, and partition
    from the source. The full residue must agree across Spark digest, Spark
    always_rerun, and recon.Proposed, and it must keep the source fields.
    """
    spec = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
    src_cents, src_service, src_merchant, src_hour, src_shard = 8000, 3, 7, 10, 0
    dst_cents, dst_service, dst_merchant, dst_hour, dst_shard = 9050, 9, 11, 20, 1
    src_pid = src_hour * G.SHARDS + src_shard
    dst_pid = dst_hour * G.SHARDS + dst_shard
    assert (src_cents, src_service, src_pid) != (dst_cents, dst_service, dst_pid)
    source_row = (0, W.TXN + 71, int(G.UNRESOLVED), src_pid, src_cents, src_service, src_merchant)
    cases = [
        ("absent", [W.bill(70, 8000, 10, 0.3, state=G.PENDING)], [], []),
        ("matched",
         [W.bill(71, src_cents, src_hour, 0.3, shard=src_shard, state=G.PENDING,
                 merchant=src_merchant, service=src_service)],
         [W.settlement(71, dst_cents, dst_hour, shard=dst_shard, merchant=dst_merchant,
                       service=dst_service)],
         [source_row]),
    ]
    root = tempfile.mkdtemp(prefix="spark_inelig_")
    spark = (SparkSession.builder.master("local[1]").appName("spark-inelig")
             .config("spark.ui.showConsoleProgress", "false")
             .config("spark.driver.memory", "1g")
             .getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    try:
        for name, billing, dest, expect in cases:
            ctx = _spark_world(spark, os.path.join(root, name), billing, dest)
            emu, _, _ = S.Proposed(digest_mode="always").turn(spec, W.ctx(("settlement",)))
            digest, dinfo = SparkSystem("proposed").turn(spark, ctx, spec)
            record, _ = SparkSystem("always_rerun").turn(spark, ctx, spec)
            assert "digest" in str(dinfo["strategy"]), dinfo["strategy"]
            got = _full(digest), _full(record), _full(emu)
            assert got[0] == got[1] == got[2] == expect, (name, got, expect)
    finally:
        spark.stop()
        shutil.rmtree(root, ignore_errors=True)


def test_float_hour_spec_is_unsupported():
    arm = SparkSystem("proposed")
    spec = S.Spec(dests=("settlement",), h0=10.5, h1=11, bound=W.BOUND)
    _res, info = arm.turn(None, {"T": W.T, "dest_index": {"settlement": 0}}, spec)
    assert info["strategy"] == "unsupported"
    mv = SparkSystem("mv_full_refresh")
    _res, info = mv.turn(None, {"T": W.T, "dest_index": {"settlement": 0}, "versions": None}, spec)
    assert info["strategy"] == "unsupported"


def test_spark_attr_plus_cross_partition_copy_is_one_duplicate():
    billing = [W.bill(7, 8000, 10, 0.3)]
    dest = [W.settlement(7, 8050, 10), W.settlement(7, 8000, 20)]
    n_pid = W.install(billing, {"settlement": dest})
    spec = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
    assert type(spec.h0) is int and type(spec.h1) is int
    emu, _, einfo = S.Proposed().turn(spec, W.ctx(("settlement",)))
    root = tempfile.mkdtemp(prefix="spark_xpart_")
    spark = (SparkSession.builder.master("local[1]").appName("spark-xpart")
             .config("spark.ui.showConsoleProgress", "false")
             .config("spark.driver.memory", "1g")
             .getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    try:
        paths = {name: _write_store(root, name, st.cols) for name, st in E.STORES.items()}
        counts = {name: _counts(st.cols, n_pid) for name, st in E.STORES.items()}
        versions = {name: st.version for name, st in E.STORES.items()}

        def changed():
            return {"_records": 0, "billing": set(), "settlement": set()}

        ctx = dict(
            W=None, T=W.T, paths=paths, counts=counts,
            dest_index={"settlement": 0},
            tf={d: E.TF[d] for d in ("settlement",)},
            changed=changed, versions=versions, digest_min_rows=10**12,
        )
        arm = SparkSystem("proposed")
        got, info = arm.turn(spark, ctx, spec)
        classes = sorted((int(got["dest"][i]), int(got["txn_id"][i]), int(got["cls"][i]))
                         for i in range(len(got["txn_id"])))
        emu_classes = sorted((int(emu["dest"][i]), int(emu["txn_id"][i]), int(emu["cls"][i]))
                             for i in range(len(emu["txn_id"])))
        assert classes == [(0, W.TXN + 7, int(G.DUPLICATE))]
        assert classes == emu_classes
        assert "probe_bytes" in info and "key_probes" in info
        assert info["guard_s"] >= 0
        # Cache holds the pre-guard slice. Drop the fast path and recompute.
        arm.last = None
        arm.last_token = None
        again, info2 = arm.turn(spark, ctx, spec)
        again_classes = sorted((int(again["dest"][i]), int(again["txn_id"][i]), int(again["cls"][i]))
                               for i in range(len(again["txn_id"])))
        assert again_classes == [(0, W.TXN + 7, int(G.DUPLICATE))]
        assert info2["guard_s"] >= 0
        assert einfo["key_rematched"] >= 1
        # The window join above already sees both copies. This is the partition-local
        # shape: hour 10 is an attribute mismatch, hour 20 is the other copy. The guard
        # must collapse that pair to one duplicate.
        local_parts = []
        for hours in ((10, 11), (20, 21)):
            pdf, _scanned, _moved = faithful_record(
                spark, paths["billing"], paths["settlement"], E.TF["settlement"], W.T, W.BOUND,
                hours=hours, timers={})
            local_parts.append(to_residue(pdf, 0))
        local = cat(local_parts)
        local_cls = sorted(int(c) for c in local["cls"])
        assert int(G.ATTR_MISMATCH) in local_cls
        repaired, gacct = S.drift_guard(local, spec, _GuardCtx(W.T, {"settlement": 0}))
        repaired_cls = sorted(int(c) for c in repaired["cls"])
        assert repaired_cls == [int(G.DUPLICATE)]
        assert gacct["rematched"] >= 1
    finally:
        spark.stop()
        shutil.rmtree(root, ignore_errors=True)


def test_versioned_external_update_and_hidden_duplicate(tmp_path):
    spark = (SparkSession.builder.master("local[1]").appName("window-dependencies")
             .config("spark.ui.showConsoleProgress", "false")
             .config("spark.driver.memory", "1g").getOrCreate())
    try:
        billing = [W.bill(41, 8000, 10, 0.3)]
        spec = S.Spec(dests=("settlement",), h0=0, h1=15, bound=W.BOUND)
        follow = S.Spec(dests=("settlement",), h0=9, h1=12, bound=W.BOUND)
        for name in ("proposed_record", "proposed"):
            arm = SparkSystem(name)
            def snapshot(phase, rows):
                return _spark_world(spark, str(tmp_path / name / phase), billing, rows)
            ctx = snapshot("initial", [W.settlement(41, 8000, 20)])
            assert not _classes(arm.turn(spark, ctx, spec)[0])
            ctx = snapshot("update", [W.settlement(41, 8050, 20)])
            ctx["versions"]["settlement"][W.pid(20, 0)] += 1
            result, info = arm.turn(spark, ctx, follow)
            assert info["strategy"] != "narrow_prior_residue"
            assert _classes(result) == [(0, W.TXN + 41, int(G.ATTR_MISMATCH))]
            ctx = snapshot("duplicate", [W.settlement(41, 8000, 10), W.settlement(41, 8000, 20)])
            result, _ = SparkSystem(name).turn(spark, ctx, spec)
            assert _classes(result) == [(0, W.TXN + 41, int(G.DUPLICATE))]
    finally:
        spark.stop()


def test_clean_bucket_is_skipped_and_real_change_detected(tmp_path):
    """A clean completed pair and a pending source without a copy are consistent."""
    spec = S.Spec(dests=("settlement",), h0=0, h1=30, bound=W.BOUND)
    spark = (SparkSession.builder.master("local[1]").appName("spark-canonical")
             .config("spark.ui.showConsoleProgress", "false").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    try:
        billing = [W.bill(81, 8000, 10, 0.3), W.bill(82, 9000, 10, 0.3, state=G.PENDING)]
        for name, dest, bad, expected in [
            ("clean", [W.settlement(81, 8000, 10)], 0, []),
            ("changed", [W.settlement(81, 8001, 10)], 1, [G.ATTR_MISMATCH]),
            ("pending", [W.settlement(81, 8000, 10), W.settlement(82, 9000, 10)], 1, [G.UNRESOLVED]),
        ]:
            ctx = _spark_world(spark, str(tmp_path/name), billing, dest)
            got, info = SparkSystem("proposed").turn(spark, ctx, spec)
            ref, _ = SparkSystem("always_rerun").turn(spark, ctx, spec)
            assert "digest" in info["strategy"]
            assert info["digest_bad_buckets"] == bad, (name, info)
            assert _full(got) == _full(ref)
            assert list(got["cls"]) == expected
    finally:
        spark.stop()
