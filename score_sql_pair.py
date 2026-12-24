"""Rebuild the findings relation from source data, validate and score saved completions."""
from collections import Counter
import hashlib
from functools import lru_cache
import json
from pathlib import Path
import sqlite3
import sys
import tempfile

import run_sql_pair as P
from run_sql_pair import H


def create_relation(snap, path):
    # Apply the reference join once for the full week and all five classes.
    # No request labels are used. Keep the source time and amount for selection.
    H.DB_PATH = str(path)
    # ISO numeric output avoids a locale lookup for each timestamp on macOS.
    def stamp(h):
        t = H.EPOCH + H.dt.timedelta(hours=float(h))
        return t.replace(tzinfo=None).isoformat(sep=" ", timespec="seconds")
    original = H.ts
    assert all(stamp(h) == original(h) for h in (0, .5, 10/3600, 167+3599/3600,168))
    try:
        H.ts = stamp
        H.build_db(snap)
    finally:
        H.ts = original
    g = dict(h0=0,h1=168,dests=H.DESTS,classes=P.CATEGORIES,amount_min_cents=None,delay_hours=0)
    select = H.reference_sql(g).replace(
        'AS system, txn_id FROM (', """AS system, txn_id, cls, cents, h,
        CASE WHEN cls='missing' THEN age ELSE 999 END AS delay_limit FROM (""").replace(
        'SELECT s.txn_id, CASE',"""SELECT s.txn_id, s.cents,
        (strftime('%s',s.event_time)-strftime('%s','2026-10-01'))/3600.0 AS h,
        (strftime('%s','2026-10-08')-strftime('%s',s.event_time))/3600.0 AS age, CASE""")
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE findings AS " + select)
    db.commit()
    db.close()


def norm(g):
    if g['action'] != 'execute':
        return dict(action=g['action'])
    return dict(action='execute',**dict(H.gold_spec(g),dests=sorted(g['dests']),classes=sorted(g['classes'])))


def score(snap, db, replies):
    @lru_cache(maxsize=64)
    def engine(keys):
        return H.execute_spec(snap, json.loads(keys))

    cases = list(P.cases())
    if replies and len(replies) != len(cases):
        raise ValueError('incomplete run')
    gold_checks = 0
    stats = {}
    for i,(suite,c,shots,arm) in enumerate(cases):
        g = norm(c['gold'])
        assert P.decode(arm,P.encode(arm,g)) == g
        if i%2 == 0:
            pair = {}
            if g['action']=='execute':
                expected = engine(json.dumps(g,sort_keys=True))
                assert set(db.execute(P.encode('sql',g))) == expected,c['id']
                gold_checks += 1
        if not replies:
            continue
        rec = replies[i]
        assert (rec['suite'],rec['id'],rec['arm']) == (suite,c['id'],arm)
        assert rec['shots']==[e['id'] for e in shots]
        assert rec['request_sha256']==hashlib.sha256(P.body(c,shots,arm)).hexdigest()
        assert rec['digest']==replies[0]['digest'] and rec['ollama']==replies[0]['ollama']
        counts = stats.setdefault(suite,Counter(both=0,neither=0,sql_only=0,slots_only=0,
                                                slots_invalid=0,sql_invalid=0))
        counts['n_'+arm]+=1
        counts[g['action']+'_n']+=int(i%2==0)
        try:
            obj = json.loads(rec['raw'])
            if rec['reason'] != 'stop' or not isinstance(obj,dict) or set(obj) != {'answer'}:
                raise ValueError('bad envelope')
            answer = obj['answer']
            pred = P.decode(arm,answer)
        except (ValueError,TypeError):
            counts[arm+'_invalid'] += 1
            pred = None
        exact = g == pred
        pair[arm] = exact
        result_ok = exact
        if pred and pred['action']=='execute':
            # Only execute after anchored grammar and range validation, read-only.
            sql = answer if arm=='sql' else P.encode('sql',pred)
            from_db = set(db.execute(sql))
            from_spec = engine(json.dumps(pred,sort_keys=True))
            assert from_db == from_spec,(arm,c['id'],len(from_db ^ from_spec))
            counts[arm+'_executions']+=1
            result_ok = g['action']=='execute' and from_db==expected
        counts[arm+'_'+g['action']+'_exact']+=int(exact)
        counts[arm+'_exact']+=int(exact)
        counts[arm+'_result']+=int(result_ok)
        if i%2:
            counts['both' if all(pair.values()) else 'slots_only' if pair['slots']
                   else 'sql_only' if pair['sql'] else 'neither']+=1
    return dict(gold_execution_checks=gold_checks,suites=stats)


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Validation requires Python assertions')
    replies = P.read(sys.argv[1]) if len(sys.argv)>1 else []
    if len(sys.argv)>1 and len(replies)!=400:
        raise SystemExit('Expected exactly 400 completions')
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/'control.sqlite'
        _,snap = H.build_world()
        create_relation(snap,path)
        db = sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
        print(json.dumps(score(snap,db,replies),indent=2,sort_keys=True))
        db.close()
