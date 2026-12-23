"""External source: UCI Online Retail II (Chen, 2019), 1,067,371 real invoice lines, 2009-12 to 2011-12.

Mapping onto the billing schema:
  txn            one invoice line
  amount         |Quantity x Price| in pence (currency GBP for every row, as in the data)
  state          COMPLETED for normal invoices with Quantity>0 and Price>0; REFUNDED for
                 cancellations (Invoice starts with 'C'); FAILED for adjustments and
                 non-positive lines
  merchant       Customer ID (missing IDs become one real hot key, 0)
  service        Country
  event_ts       real InvoiceDate, compressed linearly onto the 7-day + sessions frame
                 so the real burst/weekly/seasonal shape is kept but on a shorter clock
Destinations and their defects are still planted (that is the only way to have exact
ground truth), but values, key skew, amount distribution, and arrival shape are real.
"""
import os
import sys
import numpy as np
import pandas as pd

from . import gen as G

XLSX = "data/external/online_retail_II.xlsx"
NPZ = "data/external/online_retail_ii.npz"


def build(sessions=6, out=NPZ):
    sheets = pd.read_excel(XLSX, sheet_name=None, engine="openpyxl")
    df = pd.concat(sheets.values(), ignore_index=True)
    df = df.sort_values("InvoiceDate", kind="stable").reset_index(drop=True)
    inv = df["Invoice"].astype(str)
    q, p = df["Quantity"].to_numpy(float), df["Price"].to_numpy(float)
    state = np.where(inv.str.startswith("C"), G.REFUNDED,
                     np.where((q > 0) & (p > 0) & inv.str.isdigit(), G.COMPLETED, G.FAILED)).astype(np.int8)
    cents = np.maximum(1, np.rint(np.abs(q * p) * 100)).astype(np.int64)
    merchant = df["Customer ID"].fillna(0).astype(np.int64).to_numpy().astype(np.int32)
    service = pd.factorize(df["Country"])[0].astype(np.int16)
    t = df["InvoiceDate"].astype("int64").to_numpy().astype(np.float64)
    span = G.HISTORY_HOURS + sessions
    event_ts = (t - t.min()) / (t.max() - t.min()) * (span - 1e-6)
    np.savez(out, event_ts=event_ts, merchant=merchant, service=service, cents=cents,
             currency=np.full(len(df), 2, np.int8), state=state)
    stats = dict(rows=len(df), completed=float((state == G.COMPLETED).mean()),
                 refunded=float((state == G.REFUNDED).mean()), failed=float((state == G.FAILED).mean()),
                 customers=int(np.unique(merchant).size), null_customer_share=float((merchant == 0).mean()),
                 countries=int(service.max() + 1), median_pence=int(np.median(cents)),
                 p99_pence=int(np.percentile(cents, 99)),
                 top1pct_customer_share=float(np.sort(np.bincount(merchant[merchant > 0]))[::-1][: max(1, int(0.01 * np.unique(merchant).size))].sum() / max(1, (merchant > 0).sum())))
    return stats


if __name__ == "__main__":
    print(build(int(sys.argv[1]) if len(sys.argv) > 1 else 6))
