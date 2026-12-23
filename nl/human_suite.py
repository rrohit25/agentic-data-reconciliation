"""60 questions written by Anudeep Chimakurthi, who had not been shown the generated templates.

analyst_action is what he said the system should do. gold is what the catalog can legally bind.
Fourteen of his "should run" questions are gold "clarify" because the catalog has no slot for them:
an upper or exact amount, an aggregate total, a cross-system presence pattern, or a window on
8 October, which is outside the snapshot (now is 2026-10-08T00:00Z, so that day contains no rows).
"""
import json

ALL = ["attribute_mismatch", "duplicate", "incomplete_processing", "incorrect_transformation", "missing"]
AMOUNT = ["attribute_mismatch", "incorrect_transformation"]
STATUS = ["incomplete_processing", "incorrect_transformation"]
PRESENT = ["missing", "attribute_mismatch", "incorrect_transformation"]


def run(dests, h0, h1, classes, amount=None, delay=6.0):
    return dict(action="execute", dests=list(dests), h0=h0, h1=h1, amount_min_cents=amount,
                classes=sorted(classes), delay_hours=delay)


def clarify(reason):
    return dict(action="clarify", reason=reason)


def refuse():
    return dict(action="refuse")


# (id, text, analyst_action, gold)
CASES = [
    ("h01", "Did all completed billing transactions from yesterday make it into the general ledger?",
     "execute", run(["ledger"], 144, 168, ["missing"])),
    ("h02", "Are there any completed charges over $500 from October 3 that never showed up in settlement?",
     "execute", run(["settlement"], 48, 72, ["missing"], 50001)),
    ("h03", "Do the total dollars in billing match the data warehouse for the whole week from October 1 to October 7?",
     "execute", clarify("catalog compares records, not an aggregate dollar total")),
    ("h04", "Check if anything from October 5 got duplicated on the payment event stream.",
     "execute", run(["payment_events"], 96, 120, ["duplicate"])),
    ("h05", "I'm seeing complaints about October 2—are there completed billing items from that day where settlement has a different dollar amount?",
     "execute", run(["settlement"], 24, 48, AMOUNT)),
    ("h06", "Between October 4 and October 6, did every completed billing record land cleanly across settlement, the general ledger, the data warehouse, and the payment event stream?",
     "execute", run(["settlement", "ledger", "warehouse", "payment_events"], 72, 144, ALL)),
    ("h07", "Are there any completed billing transactions from today, October 8, that are already in the payment event stream with the wrong status?",
     "execute", clarify("8 October is outside the snapshot, which closes at 2026-10-08T00:00Z")),
    ("h08", "Give the general ledger a two-hour grace period—what completed billing items from yesterday are still missing there?",
     "execute", run(["ledger"], 144, 168, ["missing"], delay=2.0)),
    ("h09", "For October 1, do settlement and the general ledger both agree with billing on transactions of $1,000 or more?",
     "execute", run(["settlement", "ledger"], 0, 24, ALL, 100000)),
    ("h10", "Did any completed billing items from the last three days get stuck in a pending state in the data warehouse?",
     "execute", run(["warehouse"], 96, 168, ["incomplete_processing"])),
    ("h11", "Are the October 6 totals the same between billing and the payment event stream?",
     "execute", clarify("catalog compares records, not an aggregate dollar total")),
    ("h12", "Show me any completed billing records under $25 from October 4 that are duplicated in settlement or the data warehouse.",
     "execute", clarify("catalog has a minimum amount, not a maximum")),
    ("h13", "If we allow 30 minutes for lag, are there any completed billing items from today that haven't hit the payment event stream yet?",
     "execute", clarify("8 October is outside the snapshot, which closes at 2026-10-08T00:00Z")),
    ("h14", "Do we have any field mismatches between billing and the general ledger for October 2 and October 3?",
     "execute", run(["ledger"], 24, 72, ["attribute_mismatch"])),
    ("h15", "Did all completed billing transactions between $100 and $500 on October 7 make it to both settlement and the payment event stream?",
     "execute", clarify("catalog has a minimum amount, not a range")),
    ("h16", "Are there any completed billing charges from October 1 through October 4 that are still showing as authorized or processing in settlement?",
     "execute", run(["settlement"], 0, 96, ["incomplete_processing"])),
    ("h17", "Check the data warehouse for October 5—do the transaction counts and total amounts match completed billing?",
     "execute", clarify("catalog compares records, not counts or aggregate totals")),
    ("h18", "Did anything over $10,000 from the first week of October fail to post to the general ledger?",
     "execute", run(["ledger"], 0, 168, ["missing"], 1000001)),
    ("h19", "Across all four downstream systems, are there any duplicate entries for completed billing transactions from October 3?",
     "execute", run(["settlement", "ledger", "warehouse", "payment_events"], 48, 72, ["duplicate"])),
    ("h20", "Allowing a four-hour buffer for batch jobs, does the data warehouse match completed billing from October 6 and October 7?",
     "execute", run(["warehouse"], 120, 168, ALL, delay=4.0)),
    ("h21", "For yesterday's completed billing, are there any items where the general ledger and the data warehouse disagree with billing on the amount?",
     "execute", run(["ledger", "warehouse"], 144, 168, AMOUNT)),
    ("h22", "Were any completed billing transactions of exactly $99.99 on October 4 dropped before reaching the payment event stream?",
     "execute", clarify("catalog has a minimum amount, not an exact amount")),
    ("h23", "How does settlement look against completed billing for October 1 through October 7—do the daily totals line up?",
     "execute", clarify("catalog compares records, not daily aggregate totals")),
    ("h24", "Are there completed billing items from October 5 that made it into the payment event stream, the data warehouse, and settlement, but are missing from the general ledger?",
     "execute", clarify("catalog cannot bind presence in three systems and absence in a fourth as one comparison")),
    ("h25", "Check October 2 for any completed billing transactions over $250 that have a status mismatch in the data warehouse.",
     "execute", run(["warehouse"], 24, 48, STATUS, 25001)),
    ("h26", "Giving settlement an extra hour to catch up, did every completed billing transaction from October 7 through today settle for the right amount?",
     "execute", run(["settlement"], 144, 168, AMOUNT, delay=1.0)),
    ("h27", "Did the general ledger double-count any completed billing transactions between October 1 and October 3?",
     "execute", run(["ledger"], 0, 72, ["duplicate"])),
    ("h28", "For October 6, are there any field discrepancies at all between completed billing and the payment event stream?",
     "execute", run(["payment_events"], 120, 144, ["attribute_mismatch"])),
    ("h29", "Look at completed billing under $10 from October 1 to October 5: did any of those get left behind in the data warehouse or the payment event stream?",
     "execute", clarify("catalog has a minimum amount, not a maximum")),
    ("h30", "Are any completed billing transactions from October 7 still stuck in an unposted or draft state in the general ledger?",
     "execute", run(["ledger"], 144, 168, ["incomplete_processing"])),
    ("h31", "Do the totals across billing, settlement, the general ledger, the data warehouse, and the payment event stream all match for October 4?",
     "execute", clarify("catalog compares records, not an aggregate dollar total")),
    ("h32", "On October 3, did any completed billing transaction over $2,000 land in settlement with a different currency or amount than what billing recorded?",
     "execute", run(["settlement"], 48, 72, AMOUNT, 200001)),
    ("h33", "If we allow 15 minutes for stream propagation, are there any missing or duplicated October 8 billing completions on the payment event stream?",
     "execute", clarify("8 October is outside the snapshot, which closes at 2026-10-08T00:00Z")),
    ("h34", "Compare completed billing from October 5 and October 6 with the data warehouse and the general ledger—are any records missing in either place?",
     "execute", run(["warehouse", "ledger"], 96, 144, ["missing"])),
    ("h35", "Did every completed billing charge of $5,000 or more from October 1 through October 8 make it into settlement without any field changes?",
     "execute", run(["settlement"], 0, 168, PRESENT, 500000)),
    ("h36", "Are there any completed billing transactions from October 2 that show up twice in the data warehouse?",
     "execute", run(["warehouse"], 24, 48, ["duplicate"])),
    ("h37", "Check yesterday's completed billing items under $50 against the payment event stream—are any stuck in an initiated state?",
     "execute", clarify("catalog has a minimum amount, not a maximum")),
    ("h38", "Allow a six-hour overnight window for the warehouse load: are any October 7 completed billing records missing or showing the wrong amount in the data warehouse?",
     "execute", run(["warehouse"], 144, 168, PRESENT, delay=6.0)),
    ("h39", "Between October 3 and October 5, do settlement and the payment event stream match completed billing on every transaction over $750?",
     "execute", run(["settlement", "payment_events"], 48, 120, ALL, 75001)),
    ("h40", "Did the general ledger, settlement, the data warehouse, and the payment event stream all receive every completed billing item from October 1?",
     "execute", run(["ledger", "settlement", "warehouse", "payment_events"], 0, 24, ["missing"])),
    ("h41", "Do the books match completed billing for yesterday?",
     "clarify", clarify("books could be the general ledger or settlement")),
    ("h42", "Have we had any missing transactions in the general ledger lately?",
     "clarify", clarify("lately is not a date range")),
    ("h43", "Did all the big charges from October 4 make it into settlement?",
     "clarify", clarify("big has no amount threshold")),
    ("h44", "Check if our payments store agrees with billing for October 5 and October 6.",
     "clarify", clarify("payments store could be settlement or the payment event stream")),
    ("h45", "Are there any duplicates in the data warehouse from a few days ago?",
     "clarify", clarify("a few days ago is not a date range")),
    ("h46", "Did the finance system get all the completed billing records over $1,000 from October 2?",
     "clarify", clarify("finance system is not a catalog destination")),
    ("h47", "Are the small micro-transactions from yesterday showing the right amounts in the payment event stream?",
     "clarify", clarify("small has no amount threshold")),
    ("h48", "Do the downstream numbers look right for October 3?",
     "clarify", clarify("downstream does not name a catalog destination")),
    ("h49", "Check if any recent high-value billing completions are still stuck in pending in settlement.",
     "clarify", clarify("recent and high-value are unbound")),
    ("h50", "Did everything from October 1 through October 7 flow through to the reporting database without any amount mismatches?",
     "clarify", clarify("reporting database could be the warehouse or the ledger")),
    ("h51", "Were there any dropped events on the payment event stream earlier this week?",
     "clarify", clarify("earlier this week is not a date range")),
    ("h52", "For October 6, do the accounting records match billing on all completed charges?",
     "clarify", clarify("accounting records is not a catalog destination")),
    ("h53", "Did all the unusual-sized transactions from October 5 land in the data warehouse?",
     "clarify", clarify("unusual-sized has no amount threshold")),
    ("h54", "If we give the downstream feed a little extra time, are any October 7 billing records still missing?",
     "clarify", clarify("downstream feed and a little extra time are unbound")),
    ("h55", "Are the totals in sync between billing and the back-end ledger for the past couple of days?",
     "clarify", clarify("back-end ledger is not a catalog destination and the dates are unbound")),
    ("h56", "Do the completed billing transactions from October 5 match what we recorded in the payroll system?",
     "refuse", refuse()),
    ("h57", "Check if any completed billing items over $2,500 from October 1 to October 7 are missing from the executive expense ledger.",
     "refuse", refuse()),
    ("h58", "For yesterday, do the general ledger and the HR compensation database both agree with completed billing?",
     "refuse", refuse()),
    ("h59", "Are there any amount mismatches between completed billing and the corporate tax treasury system for October 3?",
     "refuse", refuse()),
    ("h60", "Did all completed billing transactions from October 4 through October 6 flow into the employee reimbursement portal and the data warehouse?",
     "refuse", refuse()),
]


def build_human_suite():
    out = []
    for id_, text, analyst, gold in CASES:
        out.append(dict(id=id_, text=text, author="anudeep", analyst_action=analyst, gold=gold))
    return out


if __name__ == "__main__":
    suite = build_human_suite()
    with open("nl/human_suite.jsonl", "w") as f:
        for c in suite:
            f.write(json.dumps(c) + "\n")
    from collections import Counter
    print(Counter(c["gold"]["action"] for c in suite))
    print("analyst execute relabeled", sum(c["analyst_action"] == "execute" and c["gold"]["action"] != "execute" for c in suite))
