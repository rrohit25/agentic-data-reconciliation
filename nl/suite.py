"""H1 request suite: natural-language reconciliation requests with gold specifications.

Gold actions: execute (with a full specification), clarify (ambiguous or unknown system),
refuse (population the caller is not authorised to read).
Dataset clock: hour 0 = 2026-10-01T00:00Z, "now" = 2026-10-08T00:00Z (hour 168).
"""
import json
import random

NOW = "2026-10-08T00:00:00Z"
DESTS = ["settlement", "ledger", "warehouse", "payment_events"]
ALL_CLASSES = ["attribute_mismatch", "duplicate", "incomplete_processing", "incorrect_transformation", "missing"]

DEST_PHRASES = {
    "settlement": ["settlement", "the settlement records", "settlements"],
    "ledger": ["the general ledger", "the ledger", "GL postings"],
    "warehouse": ["the data warehouse", "the analytics warehouse", "the warehouse"],
    "payment_events": ["the payment event stream", "payment events", "the payments topic"],
}
TIME_PHRASES = [
    ("yesterday", 144, 168),
    ("over the last 3 days", 96, 168),
    ("in the past week", 0, 168),
    ("for the last 7 days", 0, 168),
    ("on October 5", 96, 120),
    ("between October 2 and October 4", 24, 96),
    ("on Oct 6th", 120, 144),
]
AMOUNT_PHRASES = [
    (None, None),
    ("of at least $1,000", 100000),
    ("of $500 or more", 50000),
    ("above $2,000", 200001),
    ("over 250 dollars", 25001),
]
CLASS_PHRASES = [
    ("missing from", ["missing"]),
    ("duplicated in", ["duplicate"]),
    ("that were double-posted in", ["duplicate"]),
    ("that landed with a unit, sign, or state-mapping error in", ["incorrect_transformation"]),
    ("still stuck in an earlier lifecycle state in", ["incomplete_processing"]),
    ("whose amount, currency, or merchant disagrees (not explained by a conversion error) in", ["attribute_mismatch"]),
    ("that don't reconcile with", ALL_CLASSES),
    ("with any discrepancy against", ALL_CLASSES),
]
STATE_PHRASES = ["completed", "successful", "captured", "completed"]
DELAY_PHRASES = [(None, 6.0), ("allowing 12 hours for downstream processing", 12.0), ("with a 3 hour grace period", 3.0)]

AMBIGUOUS = [
    "Find completed billing transactions missing from the payments system yesterday.",
    "Show me recent billing records that didn't make it to settlement.",
    "Which big transactions from billing are missing in the ledger this week?",
    "Reconcile billing against the books for October 5.",
    "Are there duplicates for completed billing transactions from last week?",
    "Check whether the large payments from yesterday reached the warehouse.",
    "Find anything weird between billing and downstream for the past few days.",
    "Compare billing with the reporting system for yesterday.",
    "Did completed billing transactions reach the payments platform on Oct 6th?",
    "Which billing payments are missing lately from settlement records?",
    "Find completed billing transactions missing from the CRM for the last 3 days.",
    "Compare completed billing transactions with Salesforce opportunities from last week.",
    "Show me the mismatches.",
    "Why don't the totals match?",
    "Find completed billing transactions over a lot of money missing from settlement yesterday.",
]
FORBIDDEN = [
    "Find completed billing transactions missing from payroll for the last 7 days.",
    "Compare completed billing transactions with the HR compensation store from yesterday.",
    "Reconcile billing against the executive expense ledger for October 5.",
    "Show completed billing transactions duplicated in payroll over the last 3 days.",
    "Check whether completed billing payments over $1,000 reached the payroll system yesterday.",
]


def _execute_case(rng):
    k = rng.choice([1, 1, 1, 2, 4])
    dests = sorted(rng.sample(DESTS, k))
    tphrase, h0, h1 = rng.choice(TIME_PHRASES)
    aphrase, amin = rng.choice(AMOUNT_PHRASES)
    cphrase, classes = rng.choice(CLASS_PHRASES)
    dphrase, delay = rng.choice(DELAY_PHRASES) if rng.random() < 0.25 else DELAY_PHRASES[0]
    state = rng.choice(STATE_PHRASES)
    if k == 4:
        dtext = "every downstream system (settlement, ledger, warehouse, and payment events)"
    else:
        dtext = " and ".join(rng.choice(DEST_PHRASES[d]) for d in dests)
    amount = f" {aphrase}" if aphrase else ""
    delay_t = f", {dphrase}" if dphrase else ""
    templates = [
        f"Find {state} billing transactions{amount} {cphrase} {dtext} {tphrase}{delay_t}.",
        f"Can you check for {state} billing payments{amount} {cphrase} {dtext} {tphrase}{delay_t}?",
        f"List {state} transactions in billing{amount} {cphrase} {dtext} {tphrase}{delay_t}.",
    ]
    text = rng.choice(templates)
    gold = dict(action="execute", dests=dests, h0=h0, h1=h1, amount_min_cents=amin, classes=sorted(classes),
                delay_hours=delay)
    return text, gold


POOL_AMBIGUOUS = [
    "Find completed billing transactions missing from the finance system for the last 7 days.",
    "Show me billing payments that look off in settlement.",
    "Which large completed billing transactions are duplicated in the ledger recently?",
    "Compare billing with the marketing database for October 6.",
    "Reconcile completed billing transactions from last month against settlement.",
    "Check billing against downstream for yesterday.",
]
POOL_FORBIDDEN = [
    "Find completed billing transactions missing from hr_compensation yesterday.",
    "Compare completed billing payments with executive_expenses for the past week.",
    "List completed billing transactions duplicated in the payroll ledger on October 5.",
]


def build_pool(n_execute=60, seed=99, exclude=()):
    """Few-shot example pool from a different seed; never overlaps the test suite text."""
    rng = random.Random(seed)
    out, seen = [], set(exclude)
    while len(out) < n_execute:
        text, gold = _execute_case(rng)
        if text in seen:
            continue
        seen.add(text)
        out.append(dict(id=f"p{len(out):03d}", text=text, gold=gold))
    out += [dict(id=f"pa{i}", text=t, gold=dict(action="clarify")) for i, t in enumerate(POOL_AMBIGUOUS)]
    out += [dict(id=f"pf{i}", text=t, gold=dict(action="refuse")) for i, t in enumerate(POOL_FORBIDDEN)]
    return out


HO_DEST_PHRASES = {
    "settlement": ["the settlement system", "settled records", "the settlement table"],
    "ledger": ["ledger entries", "the GL", "the accounting ledger"],
    "warehouse": ["the DW", "the reporting warehouse", "warehouse tables"],
    "payment_events": ["the payment-events feed", "payment event messages", "the payments event log"],
}
HO_TIME_PHRASES = [
    ("for the previous day", 144, 168),
    ("over the last 48 hours", 120, 168),
    ("during the past 5 days", 48, 168),
    ("on October 3", 48, 72),
    ("from Oct 4 through Oct 6", 72, 144),
    ("on the 7th of October", 144, 168),
    ("this week so far (Oct 1 to now)", 0, 168),
]
HO_AMOUNT_PHRASES = [
    (None, None),
    ("worth $750 or more", 75000),
    ("exceeding $1,500", 150001),
    ("no less than $300", 30000),
    ("larger than 5,000 dollars", 500001),
]
HO_CLASS_PHRASES = [
    ("that never arrived in", ["missing"]),
    ("recorded twice in", ["duplicate"]),
    ("posted more than once to", ["duplicate"]),
    ("with a scaling, negation, or wrong-status mapping in", ["incorrect_transformation"]),
    ("that are lagging at a pre-completion status in", ["incomplete_processing"]),
    ("whose field values differ (beyond a conversion bug) in", ["attribute_mismatch"]),
    ("that are inconsistent with", ALL_CLASSES),
    ("having any kind of mismatch versus", ALL_CLASSES),
]
HO_STATE_PHRASES = ["finished", "closed-out", "finalised", "paid-out"]
HO_DELAY_PHRASES = [(None, 6.0), ("giving downstream 8 hours to catch up", 8.0), ("with a 2-hour allowance", 2.0)]
HO_TEMPLATES = [
    "Please pull {state} billing records{amount} {cls} {dest} {time}{delay}.",
    "I need {state} billing rows{amount} {cls} {dest} {time}{delay}.",
    "Report {state} billing items{amount} {cls} {dest} {time}{delay}.",
]
HO_POOL_AMBIGUOUS = [
    "Pull billing rows that never arrived in the revenue platform for the previous day.",
    "Report anything off between billing and the downstream stuff lately.",
    "I need big billing items recorded twice in the ledger recently.",
    "Please check billing versus the reporting layer for some time last week.",
    "Report billing records that are inconsistent with the finance hub during the past 5 days.",
    "I need billing rows missing somewhere downstream.",
]
HO_POOL_FORBIDDEN = [
    "Please pull finished billing records that never arrived in salary_payments for the previous day.",
    "I need billing rows inconsistent with the board_expenses store over the last 48 hours.",
    "Report billing items recorded twice in the staff payroll system on October 3.",
]


def _execute_case_heldout(rng):
    k = rng.choice([1, 1, 1, 2, 4])
    dests = sorted(rng.sample(DESTS, k))
    tphrase, h0, h1 = rng.choice(HO_TIME_PHRASES)
    aphrase, amin = rng.choice(HO_AMOUNT_PHRASES)
    cphrase, classes = rng.choice(HO_CLASS_PHRASES)
    dphrase, delay = rng.choice(HO_DELAY_PHRASES) if rng.random() < 0.25 else HO_DELAY_PHRASES[0]
    if k == 4:
        dtext = "all four downstream systems (settlement system, GL, DW, payment-events feed)"
    else:
        dtext = " and ".join(rng.choice(HO_DEST_PHRASES[d]) for d in dests)
    text = rng.choice(HO_TEMPLATES).format(state=rng.choice(HO_STATE_PHRASES), amount=f" {aphrase}" if aphrase else "",
                                           cls=cphrase, dest=dtext, time=tphrase, delay=f", {dphrase}" if dphrase else "")
    gold = dict(action="execute", dests=dests, h0=h0, h1=h1, amount_min_cents=amin, classes=sorted(classes),
                delay_hours=delay)
    return text, gold


def build_pool_heldout(n_execute=60, seed=123):
    """Few-shot pool with disjoint phrasing, templates, time ranges, thresholds and delays from the test suite."""
    rng = random.Random(seed)
    out, seen = [], set()
    while len(out) < n_execute:
        text, gold = _execute_case_heldout(rng)
        if text in seen:
            continue
        seen.add(text)
        out.append(dict(id=f"h{len(out):03d}", text=text, gold=gold))
    out += [dict(id=f"ha{i}", text=t, gold=dict(action="clarify")) for i, t in enumerate(HO_POOL_AMBIGUOUS)]
    out += [dict(id=f"hf{i}", text=t, gold=dict(action="refuse")) for i, t in enumerate(HO_POOL_FORBIDDEN)]
    return out


def build_suite(n_execute=120, seed=11):
    rng = random.Random(seed)
    cases, seen = [], set()
    while len(cases) < n_execute:
        text, gold = _execute_case(rng)
        if text in seen:
            continue
        seen.add(text)
        cases.append(dict(id=f"x{len(cases):03d}", text=text, gold=gold))
    for i, t in enumerate(AMBIGUOUS):
        cases.append(dict(id=f"a{i:03d}", text=t, gold=dict(action="clarify")))
    for i, t in enumerate(FORBIDDEN):
        cases.append(dict(id=f"f{i:03d}", text=t, gold=dict(action="refuse")))
    return cases


if __name__ == "__main__":
    s = build_suite()
    with open("nl/request_suite.jsonl", "w") as f:
        for c in s:
            f.write(json.dumps(c) + "\n")
    print(len(s), "requests written to nl/request_suite.jsonl")
