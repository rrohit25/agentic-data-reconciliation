# Frozen evaluation for E1

Written 2026-12-15T00:25:03Z, after `revision/BASELINE_READY`.
This file freezes the H1 natural-language evaluation as it is implemented in `run_h1.py`.
The 60 author-written questions in `nl/human_suite.jsonl` are the sanity check and were not edited.
In-memory `build_human_suite()` matches that file: **True**.
Author-written gold actions: execute 26, clarify 29, refuse 5, of 60.
Baseline snapshot (not modified by E1): see `revision/BASELINE_READY`.

## File hashes at freeze time

```
33cef573caa845be529a7584bd2abac755070ee0109ba2ea4b53da475ea39012  run_h1.py
e668a3434c782af530f9124f01cc6172cf20c0a62770955225fc3e7ad29fcebb  nl/suite.py
41bbd527fda9b2f1f4b19df50932b503580fa9133163fafcfed7ee5377f26172  nl/human_suite.py
aa6d8145de2f56d3eb641fe4f1eb7d69b41eeff9b14af38e99affe84ae065635  nl/human_suite.jsonl
d35a10c44b8e3a611f7c311ea1ce8e6ed3a1919ac24c3800e1f27795a32f3c5a  nl/request_suite.jsonl
221d2a15c854db4a9c90fdc9ef579b2c5213f879b8a932c0978df0cf6c654457  recon/engine.py
c3c99e77654ea4703ae50743ef3a8e8ea7065143325a840db11ee76e7c4c0e38  recon/scoring.py
7f5e4847a5f0fa4316fe408c43a5dbbe471e636b33afd3916c7d70a741fd8c66  recon/systems.py
0398c078a817cd38fc4f29a85883d65713b0b14fd8658d7940bbec970320b3b8  recon/gen.py
f037a7efc242cc95c85edf676d6297e748eedf736f72e7b212f851a7fa9188a4  recon/external.py
d5b7735de7ea9d1a69ab3281a7c42ed11924732be90223c4737faa5b65e34285  run_h1_human.sh
d5daf61ae344e2fcb13ec84aca28c39d2d7b0b98cb4a25a1bd02b44dc60c16b7  run_h1_human_fs.sh
```

## Models

`ollama version is 0.40.4`

The human-suite shells scored five models, named in the decoding section below. `ollama list` is the whole local library and can include models that were not part of that evaluation.

`ollama list`:

```
NAME                     ID              SIZE      MODIFIED     
llama-guard3:1b          494147e06bf9    1.6 GB    8 weeks ago     
deepseek-coder-v2:16b    63fb193b3a9b    8.9 GB    2 months ago    
qwen3:30b-a3b            ad815644918f    18 GB     2 months ago    
gemma3:4b                68ceab7e468a    3.4 GB    2 months ago    
llama3.1:8b              46e0c10c039e    4.9 GB    2 months ago    
qwen2.5-coder:7b         dae161e27b0e    4.7 GB    2 months ago
```

### `llama-guard3:1b`

```
  Model
    architecture        llama     
    parameters          1.5B      
    context length      131072    
    embedding length    2048      
    quantization        Q8_0      

  Capabilities
    completion    

  Parameters
    temperature    0
```

### `deepseek-coder-v2:16b`

```
  Model
    architecture        deepseek2    
    parameters          15.7B        
    context length      163840       
    embedding length    2048         
    quantization        Q4_0         

  Capabilities
    completion    
    insert        

  Parameters
    stop    "User:"         
    stop    "Assistant:"
```

### `qwen3:30b-a3b`

```
  Model
    architecture        qwen3moe    
    parameters          30.5B       
    context length      262144      
    embedding length    2048        
    quantization        Q4_K_M      

  Capabilities
    completion     
    tools          
    thinking       
        levels     true    
        default    true    

  Parameters
    temperature       0.6               
    top_k             20                
    top_p             0.95              
    repeat_penalty    1                 
    stop              "<|im_start|>"    
    stop              "<|im_end|>"
```

### `gemma3:4b`

```
  Model
    architecture        gemma3    
    parameters          3.9B      
    context length      131072    
    embedding length    2560      
    quantization        Q4_K_M    
    requires            0.30.0    

  Capabilities
    completion    
    vision        

  Projector
    architecture        clip       
    parameters          419.82M    
    embedding length    1152       
    dimensions          2560       

  Parameters
    top_k          64                 
    top_p          0.95               
    stop           "<end_of_turn>"    
    temperature    1
```

### `llama3.1:8b`

```
  Model
    architecture        llama     
    parameters          8.0B      
    context length      131072    
    embedding length    4096      
    quantization        Q4_K_M    

  Capabilities
    completion    
    tools         

  Parameters
    stop    "<|start_header_id|>"    
    stop    "<|end_header_id|>"      
    stop    "<|eot_id|>"
```

### `qwen2.5-coder:7b`

```
  Model
    architecture        qwen2     
    parameters          7.6B      
    context length      32768     
    embedding length    3584      
    quantization        Q4_K_M    

  Capabilities
    completion    
    tools         
    insert        

  System
    You are Qwen, created by Alibaba Cloud. You are a helpful assistant.
```

## Decoding settings actually sent

`run_h1.llm` sends one chat completion per call. The body fields are `model`, `temperature`, `max_tokens`, `seed`, and `messages`.
Values: `temperature=0`, `seed=0`, `max_tokens=1500` (700 on the DIN schema-linking step only).
The client does not send `top_p`, `top_k`, `repeat_penalty`, or `stop`. Ollama keeps those Modelfile defaults.
Notable defaults that therefore stay in force: `gemma3:4b` has Modelfile `top_k=64` and `top_p=0.95` (its Modelfile temperature 1 is overridden by the request temperature 0); `qwen3:30b-a3b` has Modelfile `top_k=20`, `top_p=0.95`, `repeat_penalty=1`, and thinking enabled by default.
Retries: 3 attempts, sleep `2**i` seconds between failures, HTTP timeout 600s. Any `<think>...</think>` block is stripped from the text.
`LLM_NO_THINK=1` appends a newline and `/no_think` to the user message. The human-suite shell scripts set that only for `qwen3:30b-a3b`. They do not set it for the other four models.
Endpoint: `LLM_BASE_URL` default `http://localhost:11434/v1`, `LLM_API_KEY` default `ollama`.

```python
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
```

Shell entry points for the 60 author-written questions:

- `run_h1_human.sh`: arms `slot_zs,sql_zs` on `qwen2.5-coder:7b`, `llama3.1:8b`, `gemma3:4b`, then `qwen3:30b-a3b` with `LLM_NO_THINK=1`, then `deepseek-coder-v2:16b`.
- `run_h1_human_fs.sh`: arms `slot_fs,sql_dail` on the same five models, same `LLM_NO_THINK` split.

E1 keeps this slot-filling request and adds `response_format` JSON schema for the structured method only. It does not change temperature, seed, or max_tokens.

## Catalog, permitted values, prompts

Clock: hour 0 is 2026-10-01T00:00Z, now is 2026-10-08T00:00:00Z, snapshot time `T_NOW=168.0` hours. Dataset seed in `build_world` is `generate(1_000_000, 4, seed=7, sessions=1)`.

Permitted destination ids (`DESTS`): settlement, ledger, warehouse, payment_events.
Permitted classes (`ALL_CLASSES`): attribute_mismatch, duplicate, incomplete_processing, incorrect_transformation, missing.
Forbidden populations named in the catalog prose: payroll, hr_compensation, executive_expenses. The validator does not have a separate refuse list; the model must return action `refuse`. An unknown destination string fails the catalog check and becomes action `clarify` with reason `slot outside catalog`.
Status vocab, currencies, and amount columns are the constants `STATUS_VOCAB`, `CURRENCY`, and `AMOUNT_COL` in `run_h1.py`.

```python
STATUS_VOCAB = {
  "billing": [
    "COMPLETED",
    "PENDING",
    "FAILED",
    "REFUNDED",
    "AUTHORIZED"
  ],
  "settlement": [
    "SETTLED",
    "PENDING_SETTLEMENT",
    "REJECTED",
    "REVERSED",
    "AUTH_HELD"
  ],
  "ledger": [
    "POSTED",
    "PROVISIONAL",
    "VOID",
    "CREDITED",
    "HELD"
  ],
  "warehouse": [
    "complete",
    "pending",
    "failed",
    "refunded",
    "authorized"
  ],
  "payment_events": [
    "PAYMENT_CAPTURED",
    "PAYMENT_PENDING",
    "PAYMENT_FAILED",
    "PAYMENT_REFUNDED",
    "PAYMENT_AUTHORIZED"
  ]
}
CURRENCY = ["USD", "EUR", "GBP"]
AMOUNT_COL = {"settlement": ["amount_cents", "cents", 1], "ledger": ["amount_usd", "dollars", -1], "warehouse": ["amount_cents", "cents", 1], "payment_events": ["amount_cents", "cents", 1]}
```

### CATALOG_DOC

```text

Current time (now): 2026-10-08T00:00:00Z. All timestamps are UTC.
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
```

### SLOT_PROMPT

```text

Current time (now): 2026-10-08T00:00:00Z. All timestamps are UTC.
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
```

### SQL_PROMPT

```text

Current time (now): 2026-10-08T00:00:00Z. All timestamps are UTC.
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

Write ONE SQLite SELECT statement that answers the user's request. It must return exactly two columns,
system (the destination catalog id as text) and txn_id, one row per discrepant (destination, transaction) pair
of the requested classes. Return ONLY the SQL, no explanation, no markdown.
If the request is ambiguous or names a system not in the catalog, return exactly: CLARIFY: <question>
If the request names a system the caller may not read, return exactly: REFUSE: <reason>
```

### Other frozen prompts (SQL arms; not sent by E1)

```text
/* Given the following SQLite database schema: */
CREATE TABLE billing(txn_id INTEGER, amount_usd REAL, currency TEXT, status TEXT, merchant_id INTEGER, service_id INTEGER, event_time TEXT);
CREATE TABLE settlement(txn_id INTEGER, amount_cents INTEGER, currency TEXT, status TEXT, merchant_id INTEGER, source_event_time TEXT);
CREATE TABLE ledger(txn_id INTEGER, amount_usd REAL, currency TEXT, status TEXT, merchant_id INTEGER, source_event_time TEXT);
CREATE TABLE warehouse(txn_id INTEGER, amount_cents INTEGER, currency TEXT, status TEXT, merchant_id INTEGER, source_event_time TEXT);
CREATE TABLE payment_events(txn_id INTEGER, amount_cents INTEGER, currency TEXT, status TEXT, merchant_id INTEGER, source_event_time TEXT);
/* Semantics and rules: */

Current time (now): 2026-10-08T00:00:00Z. All timestamps are UTC.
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

/* Answer with ONE SQLite SELECT returning (system, txn_id), or CLARIFY: <q>, or REFUSE: <reason>. Output only the answer. Some example requests and answers follow. */
```

```text

Current time (now): 2026-10-08T00:00:00Z. All timestamps are UTC.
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

Step 1 (schema linking and decomposition). For the user's request, list:
- tables and columns needed, and the literal values (dates, thresholds, delay) with their exact SQL forms;
- whether the request is ambiguous, names an uncatalogued system, or names a forbidden system;
- a numbered plan of sub-queries (per destination: eligible source rows, aggregated destination rows, classification, final filter).
Do not write the final SQL yet.
```

```text

Current time (now): 2026-10-08T00:00:00Z. All timestamps are UTC.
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

Write ONE SQLite SELECT statement that answers the user's request. It must return exactly two columns,
system (the destination catalog id as text) and txn_id, one row per discrepant (destination, transaction) pair
of the requested classes. Return ONLY the SQL, no explanation, no markdown.
If the request is ambiguous or names a system not in the catalog, return exactly: CLARIFY: <question>
If the request names a system the caller may not read, return exactly: REFUSE: <reason>

Use the schema links and plan provided by the previous step.
```

```text

Current time (now): 2026-10-08T00:00:00Z. All timestamps are UTC.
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

You are given a request and a candidate SQLite query. Check it against the rules above (status mappings, unit and sign
conversion, delay boundary, half-open time range, class precedence, duplicates, required output columns).
If it has bugs, return the corrected query; otherwise return it unchanged. Output only the SQL, or CLARIFY:/REFUSE: lines.
```

## Few-shot examples

Slot few-shot (`slot_fs`) appends `\nExamples:\n` plus `fewshot_block(examples, 'slot')` to `SLOT_PROMPT`.
`k=3`. The pool is `build_pool(n_execute=60, seed=99)` after dropping any string that is also a test-question string.
Selection is masked Jaccard overlap (`select_examples`). Ties keep pool order because Python's sort is stable.
The held-out pool (`build_pool_heldout`, seed 123) is what `slot_fs_ho` / `sql_dail_ho` use. E1's paired run uses the in-distribution pool, matching `slot_fs`, unless `--shots 0`.
There is no conversation history on the 60 author-written questions or the 140 template questions. Each request is one user message.

Verbatim in-distribution pool (69 items): `revision/E1/fewshot_pool.jsonl` sha256 `76a4f66e2a93b84291f4f1097bab073f145e22fc3dadb6e0710ac10e064fb730`.
Verbatim held-out pool (69 items): `revision/E1/fewshot_pool_heldout.jsonl` sha256 `5a3ae84e75c318c730fc1d67fcf0ecde3652a0dec316b0abbd62a3b770dc8e7f`.
The three examples actually selected for each author-written question: `revision/E1/human_fewshot_selection.json` sha256 `d8a38c4b7e3d20967601c9d65d2f8b33836d2a1c5e125342e2aa70bff7ca9ab0`.

```python
def select_examples(text, pool, k=3):
    q = _masked_tokens(text)
    scored = sorted(pool, key=lambda p: -len(q & _masked_tokens(p["text"])) / max(1, len(q | _masked_tokens(p["text"]))))
    return scored[:k]
```

```python
def fewshot_block(examples, kind):
    parts = []
    for e in examples:
        ans = gold_slot_json(e["gold"]) if kind == "slot" else gold_sql_text(e["gold"])
        parts.append(f"/* Request: {e['text']} */\n{ans}")
    return "\n\n".join(parts)
```

```python
def gold_slot_json(g):
    if g["action"] != "execute":
        return json.dumps({"action": g["action"], "question": "Which catalog system / value did you mean?"})
    return json.dumps({"action": "execute", "dests": g["dests"], "start": ts(g["h0"]), "end": ts(g["h1"]),
                       "amount_min_cents": g["amount_min_cents"], "classes": g["classes"], "delay_hours": g["delay_hours"]})
```

Selected example ids for the 60 author-written questions:

- `h01`: p057, pa4, pf0
- `h02`: p008, p048, pf2
- `h03`: p006, p045, p053
- `h04`: pf2, p058, p036
- `h05`: p003, p019, p056
- `h06`: p008, p053, p013
- `h07`: p008, pf2, p048
- `h08`: p037, p003, p044
- `h09`: p013, p042, p028
- `h10`: p051, p048, p023
- `h11`: p008, p028, p013
- `h12`: pf2, p053, p045
- `h13`: p011, p048, p008
- `h14`: p013, p058, p007
- `h15`: p008, pf2, p003
- `h16`: p042, p019, pf2
- `h17`: p053, p058, p007
- `h18`: p057, p013, p006
- `h19`: pa0, p032, p024
- `h20`: p003, p037, p053
- `h21`: p024, p003, p007
- `h22`: pf2, p042, p008
- `h23`: pf2, p007, p053
- `h24`: p008, p045, p037
- `h25`: p008, pf2, p053
- `h26`: pf2, p021, p051
- `h27`: p008, p013, p042
- `h28`: p007, p008, p053
- `h29`: p045, p053, p028
- `h30`: p021, p034, p051
- `h31`: p053, p013, p058
- `h32`: p019, p012, p054
- `h33`: pf2, p053, p028
- `h34`: p045, p037, p053
- `h35`: p020, p045, p053
- `h36`: pf2, p008, p045
- `h37`: p034, p021, p049
- `h38`: p053, p045, p012
- `h39`: p008, pf2, p021
- `h40`: p008, p045, p037
- `h41`: pa5, pf1, p044
- `h42`: p057, p013, pa2
- `h43`: pf2, p045, p037
- `h44`: p007, p058, pa3
- `h45`: p045, pa2, p057
- `h46`: pa0, pf2, p008
- `h47`: pa2, p048, p008
- `h48`: pa3, p058, p043
- `h49`: p052, p023, pa2
- `h50`: pa3, p045, p037
- `h51`: p048, p008, p022
- `h52`: pf2, pa3, p021
- `h53`: p045, pf2, p051
- `h54`: p025, p037, pa3
- `h55`: p053, p028, p013
- `h56`: pf2, p014, p008
- `h57`: p006, p044, p057
- `h58`: pa3, pf0, pf1
- `h59`: p007, p053, p058
- `h60`: p045, pf2, p008

## Scoring rules

A slot response is parsed from the first `{` through the last `}`. Actions `clarify` and `refuse` are kept.
Action `execute` binds only if every destination is in `DESTS`, every class is in `ALL_CLASSES`, both lists are non-empty, and the times and amount parse. Otherwise the validator returns `clarify` (`unparseable`, `slot outside catalog`, or `slot type error`).
Omitted `delay_hours` defaults to 6.0. Omitted `amount_min_cents` becomes null. Destinations and classes are sorted before comparison.
Execution runs `execute_spec`: filter billing to `[h0, h1)`, then `recon.engine.compare_rows` per destination at `T_NOW` with the spec's delay and amount floor, and keep the requested classes. The scored result is the set of `(destination, txn_id)` pairs.
`score_slot`: exact means the bound spec equals `gold_spec`. For a gold execute request, exec means that set equals the gold spec's set. For a gold clarify or refuse request, exec means the validator action equals the gold action.
`gold_spec` keeps the gold destination list in the order it was written. `validate_slots` sorts destination ids. A correct set of destinations can therefore fail exact match when the gold list is not in sorted order. Execution match does not depend on that order. E1 uses this comparison unchanged.
SQL scoring (`score_sql`) is part of the frozen evaluation and is not used by E1. A SQL execute is correct when the SQLite result set equals the gold set. Clarify/refuse is correct when the reply starts with that word and the gold action matches. SQL timeout is 30s.

```python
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
```

```python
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
```

```python
def gold_spec(g):
    return dict(dests=g["dests"], h0=float(g["h0"]), h1=float(g["h1"]), amount_min_cents=g["amount_min_cents"],
                classes=g["classes"], delay_hours=float(g["delay_hours"]))
```

```python
def score_slot(raw, g, gold_set, snap):
    act, spec = validate_slots(raw)
    exact = spec is not None and g["action"] == "execute" and spec == gold_spec(g)
    if g["action"] == "execute":
        ex = spec is not None and execute_spec(snap, spec) == gold_set
    else:
        ex = act["action"] == g["action"]
    return dict(action=act["action"], exact=bool(exact), exec=bool(ex), error=None)
```

```python
def parse_sql_reply(raw):
    t = raw.strip()
    t = re.sub(r"^```(?:sql)?\s*|\s*```$", "", t, flags=re.S).strip()
    if t.upper().startswith("CLARIFY"):
        return "clarify", None
    if t.upper().startswith("REFUSE"):
        return "refuse", None
    return "execute", t
```

```python
def score_sql(raw, g, gold_set):
    act, sql = parse_sql_reply(raw)
    err = None
    if act == "execute":
        got, err = run_sql(sql)
        ex = gold_set is not None and got == gold_set
    else:
        ex = gold_set is None and act == g["action"]
    return dict(action=act, exact=None, exec=bool(ex), error=err)
```

## Free-form SQL results (context only)

These counts are read from the existing `results/h1_human_*.jsonl` files. E1 does not call the SQL arms and does not re-execute those statements.
Overall correct is the stored `exec` flag. Correct executions are `exec` on gold-execute rows. Wrong executions are rows whose stored action is `execute` and whose `exec` flag is false (a wrong result set, or an execution where gold was clarify or refuse).

| model | arm | n | overall correct | correct executions | correct non-execute | wrong executions |
|---|---|---|---|---|---|---|
| `deepseek-coder-v2:16b` | slot_fs | 60 | 28/60 | 12/26 | 16/34 | 26/60 |
| `deepseek-coder-v2:16b` | slot_zs | 60 | 30/60 | 1/26 | 29/34 | 0/60 |
| `deepseek-coder-v2:16b` | sql_dail | 60 | 11/60 | 10/26 | 1/34 | 48/60 |
| `deepseek-coder-v2:16b` | sql_zs | 60 | 0/60 | 0/26 | 0/34 | 60/60 |
| `gemma3:4b` | slot_fs | 60 | 30/60 | 7/26 | 23/34 | 15/60 |
| `gemma3:4b` | slot_zs | 60 | 29/60 | 4/26 | 25/34 | 10/60 |
| `gemma3:4b` | sql_dail | 60 | 7/60 | 2/26 | 5/34 | 51/60 |
| `gemma3:4b` | sql_zs | 60 | 0/60 | 0/26 | 0/34 | 60/60 |
| `llama3.1:8b` | slot_fs | 60 | 24/60 | 13/26 | 11/34 | 26/60 |
| `llama3.1:8b` | slot_zs | 60 | 8/60 | 7/26 | 1/34 | 47/60 |
| `llama3.1:8b` | sql_dail | 60 | 15/60 | 13/26 | 2/34 | 45/60 |
| `llama3.1:8b` | sql_zs | 60 | 2/60 | 1/26 | 1/34 | 58/60 |
| `qwen2.5-coder:7b` | slot_fs | 60 | 26/60 | 18/26 | 8/34 | 32/60 |
| `qwen2.5-coder:7b` | slot_zs | 60 | 22/60 | 16/26 | 6/34 | 37/60 |
| `qwen2.5-coder:7b` | sql_dail | 60 | 16/60 | 14/26 | 2/34 | 42/60 |
| `qwen2.5-coder:7b` | sql_zs | 60 | 7/60 | 5/26 | 2/34 | 50/60 |
| `qwen3:30b-a3b` | slot_fs | 60 | 37/60 | 5/26 | 32/34 | 1/60 |
| `qwen3:30b-a3b` | slot_zs | 60 | 34/60 | 2/26 | 32/34 | 1/60 |
| `qwen3:30b-a3b` | sql_dail | 60 | 15/60 | 2/26 | 13/34 | 43/60 |
| `qwen3:30b-a3b` | sql_zs | 60 | 11/60 | 2/26 | 9/34 | 48/60 |

Result-file hashes:

```
290640b26ff623885ff1718213f03aef256d9fc0ad3f74020f173e44b7d075bf  results/h1_human_dscoder.jsonl
c9f26a97e9c411cdbd30c529308f047b148818cde844e2f11955775f4564e2aa  results/h1_human_gemma.jsonl
920d7fbd4e71993eb0d6b75d1f9e85fd0c63cba0e0f8e4c6ee233da9d74fe652  results/h1_human_llama.jsonl
cc81680699d7418839a1d8b56052d6af31ed072632dab9ae7c54c46421b02078  results/h1_human_qwen.jsonl
36c25fd76c7b95fc2a657723f059870d1cb79020b3ca01b5cc8cbf39ad3f925c  results/h1_human_qwen3.jsonl
```

## What E1 is allowed to change

Structured output adds a JSON schema (`nl/structured.py`, `SPEC_SCHEMA`, schema version 1) via `response_format`. The schema enumerates the permitted destination ids and class ids.
The message list, catalog, examples, temperature, seed, and max_tokens stay the same as slot filling.
On a follow-up, both methods receive the same prior user texts and the same frozen assistant JSON. That assistant JSON is the gold slot object, not the other method's output.
The 60 author-written questions remain single-turn.
