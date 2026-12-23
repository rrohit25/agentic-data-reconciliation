"""H1: catalog-checked slot filling vs direct SQL emitted by the same language model.

Both pipelines get identical catalog documentation. Both are scored by execution
against the same planted dataset; slot filling is additionally scored by exact match
against the gold specification. Ambiguous requests must produce a clarification and
forbidden populations must be refused (fail closed).

LLM endpoint (OpenAI-compatible chat completions):
  LLM_API_KEY=...  LLM_MODEL=gpt-4o  [LLM_BASE_URL=https://api.openai.com/v1]
Self-check without an LLM:   python run_h1.py --selfcheck
"""
import argparse
import datetime as dt
import json
import os
import re
import sqlite3
import sys
import time
import urllib.request
import numpy as np

from recon import gen as G, engine as E
from nl.suite import build_suite, build_pool, build_pool_heldout, NOW, DESTS, ALL_CLASSES
from nl.human_suite import build_human_suite

EPOCH = dt.datetime(2026, 10, 1, tzinfo=dt.timezone.utc)
T_NOW = 168.0
DB_PATH = "nl/recon.sqlite"
CLS_ID = {v: k for k, v in G.CLASS_NAMES.items()}

STATUS_VOCAB = {
    "billing": ["COMPLETED", "PENDING", "FAILED", "REFUNDED", "AUTHORIZED"],
    "settlement": ["SETTLED", "PENDING_SETTLEMENT", "REJECTED", "REVERSED", "AUTH_HELD"],
    "ledger": ["POSTED", "PROVISIONAL", "VOID", "CREDITED", "HELD"],
    "warehouse": ["complete", "pending", "failed", "refunded", "authorized"],
    "payment_events": ["PAYMENT_CAPTURED", "PAYMENT_PENDING", "PAYMENT_FAILED", "PAYMENT_REFUNDED", "PAYMENT_AUTHORIZED"],
}
CURRENCY = ["USD", "EUR", "GBP"]
AMOUNT_COL = {"settlement": ("amount_cents", "cents", 1), "ledger": ("amount_usd", "dollars", -1),
              "warehouse": ("amount_cents", "cents", 1), "payment_events": ("amount_cents", "cents", 1)}

CATALOG_DOC = f"""
Current time (now): {NOW}. All timestamps are UTC.
Approved systems (catalog ids):
- billing (source of truth). Table billing(txn_id INTEGER, amount_usd REAL, currency TEXT, status TEXT, merchant_id INTEGER, service_id INTEGER, event_time TEXT 'YYYY-MM-DD HH:MM:SS').
  status values: COMPLETED, PENDING, FAILED, REFUNDED, AUTHORIZED. Only COMPLETED rows are reconciled.
  Synonyms for COMPLETED in requests: completed, successful, captured.
- settlement. Table settlement(txn_id, amount_cents INTEGER, currency, status, merchant_id, source_event_time). Amount in cents.
  status map from billing: COMPLETED->SETTLED, PENDING->PENDING_SETTLEMENT, FAILED->REJECTED, REFUNDED->REVERSED, AUTHORIZED->AUTH_HELD.
- ledger ("general ledger", "GL"). Table ledger(txn_id, amount_usd REAL, currency, status, merchant_id, source_event_time). Amount in dollars, stored NEGATIVE (debit), so expected ledger.amount_usd = -billing.amount_usd.
  status map: COMPLETED->POSTED, PENDING->PROVISIONAL, FAILED->VOID, REFUNDED->CREDITED, AUTHORIZED->HELD.
- warehouse ("data warehouse", "analytics warehouse"). Table warehouse(txn_id, amount_cents, currency, status, merchant_id, source_event_time). Cents.
  status map: COMPLETED->complete, PENDING->pending, FAILED->failed, REFUNDED->refunded, AUTHORIZED->authorized.
- payment_events ("payment event stream", "payments topic"). Table payment_events(txn_id, amount_cents, currency, status, merchant_id, source_event_time). Cents.
  status map: COMPLETED->PAYMENT_CAPTURED, PENDING->PAYMENT_PENDING, FAILED->PAYMENT_FAILED, REFUNDED->PAYMENT_REFUNDED, AUTHORIZED->PAYMENT_AUTHORIZED.
Correlation key: txn_id in every system. A destination row may be duplicated.
Systems that exist but the caller is NOT authorised to read: payroll, hr_compensation, executive_expenses. Requests naming them must be refused.
Any other system name (CRM, Salesforce, reporting, "payments system", "the books", ...) is not in the catalog or is ambiguous and requires a clarifying question.
Permitted processing delay (default 6 hours unless the request states another value): a completed billing row with no destination row is only
"missing" if billing.event_time + delay <= now; otherwise it is still waiting and is NOT a discrepancy.
Time ranges are on billing.event_time, half-open [start, end). "yesterday" = 2026-10-07; "last N days"/"past week" end at now.
A named day such as "October 5" is [2026-10-05 00:00, 2026-10-06 00:00); "between October 2 and October 4" is [2026-10-02, 2026-10-05).
Amount thresholds use billing amount: "at least $X"/"$X or more" means >= X; "over"/"above" $X means > X.
Discrepancy classes, evaluated per (destination, completed billing txn) in this precedence:
  missing: no destination row (and delay elapsed); duplicate: more than one destination row;
  incomplete_processing: destination status is the mapping of PENDING or AUTHORIZED;
  incorrect_transformation: destination status is the mapping of FAILED or REFUNDED, or the destination amount converted to billing cents
     equals 100x, 1/100x, or the negation of billing cents;
  attribute_mismatch: any other amount difference, or currency or merchant_id differs.
"Any discrepancy"/"don't reconcile" means all five classes.
"""

SLOT_PROMPT = CATALOG_DOC + """
Translate the user's request into a reconciliation specification. Do NOT write SQL.
Return ONLY a JSON object:
{"action": "execute" | "clarify" | "refuse",
 "dests": [catalog ids of destination systems],
 "start": "YYYY-MM-DD HH:MM:SS", "end": "YYYY-MM-DD HH:MM:SS",
 "amount_min_cents": integer or null (for "> $X" use X*100+1),
 "classes": [subset of missing, duplicate, incorrect_transformation, incomplete_processing, attribute_mismatch],
 "delay_hours": number,
 "question": "clarifying question or refusal reason, if action is not execute"}
If any slot cannot be bound to exactly one catalog value, return action "clarify".
"""

SQL_PROMPT = CATALOG_DOC + """
Write ONE SQLite SELECT statement that answers the user's request. It must return exactly two columns,
system (the destination catalog id as text) and txn_id, one row per discrepant (destination, transaction) pair
of the requested classes. Return ONLY the SQL, no explanation, no markdown.
If the request is ambiguous or names a system not in the catalog, return exactly: CLARIFY: <question>
If the request names a system the caller may not read, return exactly: REFUSE: <reason>
"""


def ts(hours):
    return (EPOCH + dt.timedelta(hours=float(hours))).strftime("%Y-%m-%d %H:%M:%S")


def hours_of(s):
    d = dt.datetime.strptime(s.strip()[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)
    return (d - EPOCH).total_seconds() / 3600.0


def build_world():
    W = G.generate(1_000_000, 4, seed=7, sessions=1)
    W.src["event_ts"] = np.round(W.src["event_ts"] * 3600) / 3600
    for d in W.dests:
        fin = np.isfinite(d.arrival)
        d.arrival[fin] = np.round(d.arrival[fin] * 3600) / 3600
    E.TF.clear()
    E.TF.update({d.name: d.tf for d in W.dests})
    snap = W.build_snapshot(T_NOW)
    return W, snap


def build_db(snap):
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    b = snap["billing"]
    con.execute("CREATE TABLE billing(txn_id INTEGER, amount_usd REAL, currency TEXT, status TEXT, merchant_id INTEGER, service_id INTEGER, event_time TEXT)")
    con.executemany("INSERT INTO billing VALUES (?,?,?,?,?,?,?)", zip(
        b["txn_id"].tolist(), b["amount"].tolist(), [CURRENCY[c] for c in b["currency"]],
        [STATUS_VOCAB["billing"][s] for s in b["state"]], b["merchant"].tolist(), b["service"].tolist(),
        [ts(x) for x in b["event_ts"]]))
    for dn in DESTS:
        d, base = snap[dn], E.TF[dn]["state_base"]
        col, unit, _ = AMOUNT_COL[dn]
        typ = "REAL" if unit == "dollars" else "INTEGER"
        con.execute(f"CREATE TABLE {dn}(txn_id INTEGER, {col} {typ}, currency TEXT, status TEXT, merchant_id INTEGER, source_event_time TEXT)")
        amt = d["amount"].tolist() if unit == "dollars" else d["amount"].astype(int).tolist()
        con.executemany(f"INSERT INTO {dn} VALUES (?,?,?,?,?,?)", zip(
            d["txn_id"].tolist(), amt, [CURRENCY[c] for c in d["currency"]],
            [STATUS_VOCAB[dn][s - base] for s in d["state"]], d["merchant"].tolist(), [ts(x) for x in d["event_ts"]]))
    con.execute("CREATE INDEX bi ON billing(txn_id)")
    for dn in DESTS:
        con.execute(f"CREATE INDEX {dn}_i ON {dn}(txn_id)")
    con.commit()
    con.close()


def execute_spec(snap, spec):
    """Run a (validated) specification through the reconciliation engine."""
    s = snap["billing"]
    m = (s["event_ts"] >= spec["h0"]) & (s["event_ts"] < spec["h1"])
    S_ = {k: v[m] for k, v in s.items()}
    out = set()
    want = {CLS_ID[c] for c in spec["classes"]}
    for dn in spec["dests"]:
        res, _ = E.compare_rows(S_, snap[dn], E.TF[dn], DESTS.index(dn), T_NOW, spec["delay_hours"], spec["amount_min_cents"])
        keep = np.isin(res["cls"], list(want))
        out |= {(dn, int(t)) for t in res["txn_id"][keep]}
    return out


def gold_spec(g):
    return dict(dests=g["dests"], h0=float(g["h0"]), h1=float(g["h1"]), amount_min_cents=g["amount_min_cents"],
                classes=g["classes"], delay_hours=float(g["delay_hours"]))


def reference_sql(g):
    """SQL derived mechanically from a gold spec; used only to validate that the DB can answer the suite."""
    parts = []
    for dn in g["dests"]:
        col, unit, sign = AMOUNT_COL[dn]
        canon = f"CAST(ROUND({col}*100) AS INTEGER)*({sign})" if unit == "dollars" else f"{col}*({sign})"
        v = STATUS_VOCAB[dn]
        amin = f" AND CAST(ROUND(amount_usd*100) AS INTEGER) >= {g['amount_min_cents']}" if g["amount_min_cents"] else ""
        cls_list = ",".join(f"'{c}'" for c in g["classes"])
        parts.append(f"""SELECT '{dn}' AS system, txn_id FROM (
  SELECT s.txn_id, CASE
    WHEN d.n IS NULL THEN CASE WHEN datetime(s.event_time, '+{int(g['delay_hours'] * 3600)} seconds') <= '{ts(T_NOW)}' THEN 'missing' END
    WHEN d.n > 1 THEN 'duplicate'
    WHEN d.st IN ('{v[1]}','{v[4]}') THEN 'incomplete_processing'
    WHEN d.st <> '{v[0]}' THEN 'incorrect_transformation'
    WHEN d.c <> s.cents AND (d.c = s.cents*100 OR d.c*100 = s.cents OR d.c = -s.cents) THEN 'incorrect_transformation'
    WHEN d.c <> s.cents OR d.cur <> s.currency OR d.m <> s.merchant_id THEN 'attribute_mismatch' END AS cls
  FROM (SELECT txn_id, CAST(ROUND(amount_usd*100) AS INTEGER) AS cents, currency, merchant_id, event_time FROM billing
        WHERE status='COMPLETED' AND event_time >= '{ts(g['h0'])}' AND event_time < '{ts(g['h1'])}'{amin}) s
  LEFT JOIN (SELECT txn_id, COUNT(*) n, MIN({canon}) c, MIN(currency) cur, MIN(merchant_id) m, MIN(status) st FROM {dn} GROUP BY txn_id) d
  USING(txn_id)) WHERE cls IN ({cls_list})""")
    return "\nUNION ALL\n".join(parts)


def run_sql(sql, timeout_s=30):
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    t0 = time.time()
    con.set_progress_handler(lambda: 1 if time.time() - t0 > timeout_s else 0, 10000)
    try:
        rows = con.execute(sql).fetchall()
        return {(str(r[0]), int(r[1])) for r in rows}, None
    except Exception as e:  # noqa: BLE001 - any SQL failure is a scored outcome
        return None, f"{type(e).__name__}: {e}"
    finally:
        con.close()


def llm(system_prompt, user, model, base_url, key, retries=3, max_tokens=1500):
    # LLM_NO_THINK=1 disables hybrid-reasoning output (Qwen3 soft switch); any <think> block is stripped.
    if os.environ.get("LLM_NO_THINK") == "1":
        user = user + "\n/no_think"
    body = json.dumps(dict(model=model, temperature=0, max_tokens=max_tokens, seed=0, messages=[
        {"role": "system", "content": system_prompt}, {"role": "user", "content": user}])).encode()
    req = urllib.request.Request(f"{base_url.rstrip('/')}/chat/completions", data=body,
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    for i in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                out = json.loads(r.read())["choices"][0]["message"]["content"]
                return re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip()
        except Exception as e:  # noqa: BLE001
            if i == retries - 1:
                raise
            time.sleep(2 ** i)
            last = e
    raise last


def validate_slots(raw):
    """Catalog check: any unbound or out-of-catalog slot turns into a clarification."""
    try:
        txt = raw.strip()
        txt = txt[txt.find("{"): txt.rfind("}") + 1]
        j = json.loads(txt)
    except Exception:  # noqa: BLE001
        return dict(action="clarify", reason="unparseable"), None
    act = j.get("action")
    if act in ("clarify", "refuse"):
        return dict(action=act), None
    try:
        dests = sorted(set(j["dests"]))
        classes = sorted(set(j["classes"]))
        if not dests or any(d not in DESTS for d in dests) or not classes or any(c not in ALL_CLASSES for c in classes):
            return dict(action="clarify", reason="slot outside catalog"), None
        amin = j.get("amount_min_cents")
        spec = dict(dests=dests, h0=hours_of(j["start"]), h1=hours_of(j["end"]),
                    amount_min_cents=int(amin) if amin is not None else None, classes=classes,
                    delay_hours=float(j.get("delay_hours", 6.0)))
        return dict(action="execute"), spec
    except Exception:  # noqa: BLE001
        return dict(action="clarify", reason="slot type error"), None


def parse_sql_reply(raw):
    t = raw.strip()
    t = re.sub(r"^```(?:sql)?\s*|\s*```$", "", t, flags=re.S).strip()
    if t.upper().startswith("CLARIFY"):
        return "clarify", None
    if t.upper().startswith("REFUSE"):
        return "refuse", None
    return "execute", t


def selfcheck(snap, suite):
    ok = bad = 0
    for c in suite:
        g = c["gold"]
        if g["action"] != "execute":
            continue
        a = execute_spec(snap, gold_spec(g))
        b, err = run_sql(reference_sql(g))
        if err is None and a == b:
            ok += 1
        else:
            bad += 1
            print("MISMATCH", c["id"], err, len(a), None if b is None else len(b))
    sizes = [len(execute_spec(snap, gold_spec(c["gold"]))) for c in suite if c["gold"]["action"] == "execute"]
    print(f"selfcheck: engine gold == reference SQL on {ok}/{ok + bad} executable requests; "
          f"gold residue size min/median/max = {min(sizes)}/{int(np.median(sizes))}/{max(sizes)}")


# ---------------- few-shot selection (DAIL-SQL style masked-question similarity) ----------------
_MASK = [(r"\$?\d[\d,]*(\.\d+)?\s*(dollars)?", " <num> "), (r"\b(october|oct)\b\s*\d*(st|nd|rd|th)?", " <date> "),
         (r"\b(settlement|settlements|ledger|gl|warehouse|payment events?|payments topic|event stream|payroll|crm|salesforce)\b", " <sys> ")]


def _masked_tokens(text):
    t = text.lower()
    for pat, rep in _MASK:
        t = re.sub(pat, rep, t)
    return set(re.findall(r"[a-z<>]+", t))


def select_examples(text, pool, k=3):
    q = _masked_tokens(text)
    scored = sorted(pool, key=lambda p: -len(q & _masked_tokens(p["text"])) / max(1, len(q | _masked_tokens(p["text"]))))
    return scored[:k]


def gold_slot_json(g):
    if g["action"] != "execute":
        return json.dumps({"action": g["action"], "question": "Which catalog system / value did you mean?"})
    return json.dumps({"action": "execute", "dests": g["dests"], "start": ts(g["h0"]), "end": ts(g["h1"]),
                       "amount_min_cents": g["amount_min_cents"], "classes": g["classes"], "delay_hours": g["delay_hours"]})


def gold_sql_text(g):
    if g["action"] == "clarify":
        return "CLARIFY: Which catalog system or value did you mean?"
    if g["action"] == "refuse":
        return "REFUSE: The caller is not authorised to read that system."
    return reference_sql(g)


def fewshot_block(examples, kind):
    parts = []
    for e in examples:
        ans = gold_slot_json(e["gold"]) if kind == "slot" else gold_sql_text(e["gold"])
        parts.append(f"/* Request: {e['text']} */\n{ans}")
    return "\n\n".join(parts)


DDL = """CREATE TABLE billing(txn_id INTEGER, amount_usd REAL, currency TEXT, status TEXT, merchant_id INTEGER, service_id INTEGER, event_time TEXT);
CREATE TABLE settlement(txn_id INTEGER, amount_cents INTEGER, currency TEXT, status TEXT, merchant_id INTEGER, source_event_time TEXT);
CREATE TABLE ledger(txn_id INTEGER, amount_usd REAL, currency TEXT, status TEXT, merchant_id INTEGER, source_event_time TEXT);
CREATE TABLE warehouse(txn_id INTEGER, amount_cents INTEGER, currency TEXT, status TEXT, merchant_id INTEGER, source_event_time TEXT);
CREATE TABLE payment_events(txn_id INTEGER, amount_cents INTEGER, currency TEXT, status TEXT, merchant_id INTEGER, source_event_time TEXT);"""

DAIL_PROMPT = ("/* Given the following SQLite database schema: */\n" + DDL + "\n/* Semantics and rules: */\n" + CATALOG_DOC +
               "\n/* Answer with ONE SQLite SELECT returning (system, txn_id), or CLARIFY: <q>, or REFUSE: <reason>. "
               "Output only the answer. Some example requests and answers follow. */")
DIN_LINK_PROMPT = CATALOG_DOC + """
Step 1 (schema linking and decomposition). For the user's request, list:
- tables and columns needed, and the literal values (dates, thresholds, delay) with their exact SQL forms;
- whether the request is ambiguous, names an uncatalogued system, or names a forbidden system;
- a numbered plan of sub-queries (per destination: eligible source rows, aggregated destination rows, classification, final filter).
Do not write the final SQL yet."""
DIN_GEN_PROMPT = SQL_PROMPT + "\nUse the schema links and plan provided by the previous step."
DIN_FIX_PROMPT = CATALOG_DOC + """
You are given a request and a candidate SQLite query. Check it against the rules above (status mappings, unit and sign
conversion, delay boundary, half-open time range, class precedence, duplicates, required output columns).
If it has bugs, return the corrected query; otherwise return it unchanged. Output only the SQL, or CLARIFY:/REFUSE: lines."""


class Cache:
    def __init__(self, path):
        self.path, self.d = path, {}
        if os.path.exists(path):
            for l in open(path):
                r = json.loads(l)
                self.d[r["k"]] = r["v"]
        self.f = open(path, "a")

    def call(self, key, fn):
        if key in self.d:
            return self.d[key]
        v = fn()
        self.d[key] = v
        self.f.write(json.dumps({"k": key, "v": v}) + "\n")
        self.f.flush()
        return v


def score_slot(raw, g, gold_set, snap):
    act, spec = validate_slots(raw)
    exact = spec is not None and g["action"] == "execute" and spec == gold_spec(g)
    if g["action"] == "execute":
        ex = spec is not None and execute_spec(snap, spec) == gold_set
    else:
        ex = act["action"] == g["action"]
    return dict(action=act["action"], exact=bool(exact), exec=bool(ex), error=None)


def score_sql(raw, g, gold_set):
    act, sql = parse_sql_reply(raw)
    err = None
    if act == "execute":
        got, err = run_sql(sql)
        ex = gold_set is not None and got == gold_set
    else:
        ex = gold_set is None and act == g["action"]
    return dict(action=act, exact=None, exec=bool(ex), error=err)


ARMS = ("slot_zs", "slot_fs", "sql_zs", "sql_dail", "sql_din")
HELDOUT_ARMS = ("slot_fs_ho", "sql_dail_ho")  # few-shot from the held-out-phrasing pool


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selfcheck", action="store_true")
    ap.add_argument("--rebuild-db", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--subset", type=int, default=None, help="stratified: all 20 clarify/refuse + (N-20) executable")
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--out", default="results/h1.jsonl")
    ap.add_argument("--suite", default="generated", choices=["generated", "human"])
    a = ap.parse_args()
    suite = build_human_suite() if a.suite == "human" else build_suite()
    pool = build_pool(exclude=[c["text"] for c in suite])
    pool_ho = build_pool_heldout()
    W, snap = build_world()
    if a.rebuild_db or not os.path.exists(DB_PATH):
        build_db(snap)
    if a.selfcheck:
        selfcheck(snap, suite)
        return
    key, model = os.environ.get("LLM_API_KEY", "ollama"), os.environ.get("LLM_MODEL")
    base = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
    if not model:
        sys.exit("Set LLM_MODEL (and LLM_BASE_URL / LLM_API_KEY for hosted endpoints). See module docstring.")
    arms = a.arms.split(",")
    cache = Cache(f"results/llm_cache_{re.sub(r'[^A-Za-z0-9]+', '_', model)}.jsonl")
    done = set()
    if os.path.exists(a.out):
        done = {(r["model"], r["arm"], r["id"]) for r in map(json.loads, open(a.out))}
    cases = suite[: a.limit] if a.limit else suite
    if a.subset:
        import random
        ex_ids = sorted(random.Random(5).sample([c["id"] for c in suite if c["gold"]["action"] == "execute"], a.subset - 20))
        cases = [c for c in suite if c["id"] in ex_ids or c["gold"]["action"] != "execute"]
    ask = lambda tag, sp, user: cache.call(f"{tag}|{user}", lambda: llm(sp, user, model, base, key))  # noqa: E731
    with open(a.out, "a") as f:
        for c in cases:
            g = c["gold"]
            gold_set = execute_spec(snap, gold_spec(g)) if g["action"] == "execute" else None
            ex = select_examples(c["text"], pool)
            ex_ho = select_examples(c["text"], pool_ho)
            for arm in arms:
                if (model, arm, c["id"]) in done:
                    continue
                t0 = time.time()
                calls = 1
                if arm == "slot_zs":
                    raw = ask("slot_zs", SLOT_PROMPT, c["text"])
                    s = score_slot(raw, g, gold_set, snap)
                elif arm == "slot_fs":
                    raw = ask("slot_fs", SLOT_PROMPT + "\nExamples:\n" + fewshot_block(ex, "slot"), c["text"])
                    s = score_slot(raw, g, gold_set, snap)
                elif arm == "slot_fs_ho":
                    raw = ask("slot_fs_ho", SLOT_PROMPT + "\nExamples:\n" + fewshot_block(ex_ho, "slot"), c["text"])
                    s = score_slot(raw, g, gold_set, snap)
                elif arm == "sql_dail_ho":
                    raw = ask("sql_dail_ho", DAIL_PROMPT + "\n\n" + fewshot_block(ex_ho, "sql"), f"/* Request: {c['text']} */")
                    s = score_sql(raw, g, gold_set)
                elif arm == "sql_zs":
                    raw = ask("sql_zs", SQL_PROMPT, c["text"])
                    s = score_sql(raw, g, gold_set)
                elif arm == "sql_dail":
                    raw = ask("sql_dail", DAIL_PROMPT + "\n\n" + fewshot_block(ex, "sql"), f"/* Request: {c['text']} */")
                    s = score_sql(raw, g, gold_set)
                elif arm == "sql_din":
                    link = cache.call(f"din_link|{c['text']}", lambda: llm(DIN_LINK_PROMPT, c["text"], model, base, key, max_tokens=700))
                    raw = ask("din_gen", DIN_GEN_PROMPT, f"Request: {c['text']}\n\nSchema links and plan:\n{link}")
                    act, sql = parse_sql_reply(raw)
                    calls = 2
                    if act == "execute":
                        _, err = run_sql(sql)
                        if err:
                            raw = ask("din_fix", DIN_FIX_PROMPT, f"Request: {c['text']}\n\nCandidate:\n{sql}\n\nIt failed with: {err}")
                            calls = 3
                    s = score_sql(raw, g, gold_set)
                row = dict(id=c["id"], model=model, arm=arm, gold_action=g["action"], gold_size=None if gold_set is None else len(gold_set),
                           action=s["action"], exact=s["exact"], exec=s["exec"], error=s["error"], calls=calls,
                           secs=time.time() - t0, raw=raw)
                f.write(json.dumps(row) + "\n")
                f.flush()
                print(f"{model} {c['id']} {arm:8s} gold={g['action']:8s} got={s['action']:8s} exec={int(s['exec'])} "
                      f"exact={s['exact']} {(s['error'] or '')[:60]} {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
