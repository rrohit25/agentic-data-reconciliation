"""Structured-output reconciliation specifications (E1).

The system prompt, few-shot examples, and conversation history are the ones slot
filling already uses. The only request difference is Ollama JSON-schema decoding:
``response_format.type = json_schema``. Ollama applies that schema as the native
``format`` grammar. The returned text is still passed through
``run_h1.validate_slots`` and, when it binds, ``run_h1.execute_spec``.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

import run_h1 as H

# Permitted destination ids and discrepancy classes. These are the catalog values
# slot filling is allowed to bind (nl.suite.DESTS / ALL_CLASSES). Out-of-catalog
# names cannot be emitted inside dests; refusal or clarification is an action.
DEST_ENUM = ["settlement", "ledger", "warehouse", "payment_events"]
CLASS_ENUM = [
    "missing",
    "duplicate",
    "incorrect_transformation",
    "incomplete_processing",
    "attribute_mismatch",
]

SPEC_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ["execute", "clarify", "refuse"]},
        "dests": {"type": "array", "items": {"type": "string", "enum": DEST_ENUM}},
        "start": {"type": "string"},
        "end": {"type": "string"},
        "amount_min_cents": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "classes": {"type": "array", "items": {"type": "string", "enum": CLASS_ENUM}},
        "delay_hours": {"type": "number"},
        "question": {"type": "string"},
    },
    "required": [
        "action",
        "dests",
        "start",
        "end",
        "amount_min_cents",
        "classes",
        "delay_hours",
        "question",
    ],
}

SCHEMA_NAME = "reconciliation_spec"
# Bump if SPEC_SCHEMA changes so cached completions are not reused.
SCHEMA_VERSION = 1

# Matched to run_h1.llm. Not set here: top_p, top_k, repeat_penalty, stop.
TEMPERATURE = 0
SEED = 0
MAX_TOKENS = 1500
TIMEOUT_S = 600
RETRIES = 3


def schema_response_format():
    return {
        "type": "json_schema",
        "json_schema": {"name": SCHEMA_NAME, "strict": True, "schema": SPEC_SCHEMA},
    }


def build_messages(system_prompt, user, history=None):
    """Same message list slot filling would send, plus optional prior turns.

    ``history`` is a list of {"user": str, "assistant": str}. The assistant
    strings are supplied by the caller (frozen gold on a follow-up). They are
    not the other method's output. ``LLM_NO_THINK=1`` appends ``\\n/no_think``
    to the current user message only, as ``run_h1.llm`` does.
    """
    if os.environ.get("LLM_NO_THINK") == "1":
        user = user + "\n/no_think"
    msgs = [{"role": "system", "content": system_prompt}]
    for turn in history or []:
        msgs.append({"role": "user", "content": turn["user"]})
        if turn.get("assistant") is not None:
            msgs.append({"role": "assistant", "content": turn["assistant"]})
    msgs.append({"role": "user", "content": user})
    return msgs


def request_payload(system_prompt, user, model, history=None, schema=False, max_tokens=MAX_TOKENS, think=None):
    payload = dict(
        model=model,
        temperature=TEMPERATURE,
        max_tokens=max_tokens,
        seed=SEED,
        messages=build_messages(system_prompt, user, history),
    )
    if schema:
        payload["response_format"] = schema_response_format()
    # qwen3's OpenAI shim ignores this and spends max_tokens on a reasoning field,
    # which truncates or empties the JSON. The native chat API honors it.
    if think is not None:
        payload["think"] = think
    return payload


def _content_from_choice(data):
    msg = data["choices"][0]["message"]
    content = msg.get("content") or ""
    if not str(content).strip() and msg.get("tool_calls"):
        fn = msg["tool_calls"][0].get("function") or {}
        args = fn.get("arguments")
        content = args if isinstance(args, str) else json.dumps(args)
    return re.sub(r"<think>.*?</think>", "", str(content), flags=re.S).strip()


def parse_model_action(raw):
    """Action the model emitted, before ``validate_slots`` rewrites it.

    Uses the same ``{...}`` slice as ``run_h1.validate_slots``. An object whose
    action is not execute, clarify, or refuse is ``unparseable``.
    """
    if raw is None or not str(raw).strip():
        return "unparseable", None
    try:
        txt = str(raw).strip()
        body = txt[txt.find("{"): txt.rfind("}") + 1]
        obj = json.loads(body)
    except Exception:  # noqa: BLE001
        return "unparseable", None
    action = obj.get("action") if isinstance(obj, dict) else None
    if action not in ("execute", "clarify", "refuse"):
        return "unparseable", obj if isinstance(obj, dict) else None
    return action, obj


def normalize_spec(spec):
    """Spec identity used for exact match: sorted destinations and classes, numeric coercion."""
    if spec is None:
        return None
    amount = spec.get("amount_min_cents")
    return (
        tuple(sorted(spec["dests"])),
        float(spec["h0"]),
        float(spec["h1"]),
        None if amount is None else int(amount),
        tuple(sorted(spec["classes"])),
        float(spec["delay_hours"]),
    )


def score_response(raw, gold, execute=None, gold_set=None):
    """Score one model reply.

    Primary outcome is the raw action plus exact spec equality. ``validate_slots``
    still decides whether a spec may run. An ``execute`` that the validator
    rewrites to ``clarify`` is ``validator_blocked`` and is not a clarification.

    ``execute(spec)`` returns the ``(destination, txn_id)`` set. Result-set
    equality is secondary and does not make a non-exact spec correct.

    Post-validator fields reproduce the previous scorer: result-set equality,
    and clarification credit for the validator's action.
    """
    raw_action, _obj = parse_model_action(raw)
    val_act, spec = H.validate_slots(raw if raw is not None else "")
    validator_action = val_act["action"]
    validator_blocked = raw_action == "execute" and spec is None
    gold_bound = H.gold_spec(gold) if gold.get("action") == "execute" else None
    exact_spec = bool(
        gold_bound is not None and spec is not None and normalize_spec(spec) == normalize_spec(gold_bound)
    )
    post_exact = bool(gold_bound is not None and spec is not None and spec == gold_bound)
    got = execute(spec) if spec is not None and execute is not None else None
    if gold.get("action") != "execute":
        result_set_match = None
    elif spec is None or execute is None:
        result_set_match = False
    else:
        if gold_set is None:
            gold_set = execute(gold_bound)
        result_set_match = got == gold_set
    if gold.get("action") == "execute":
        correct_execution = exact_spec
        correct_clarification = None
        correct_refusal = None
        overall = exact_spec
    elif gold.get("action") == "clarify":
        correct_execution = None
        correct_clarification = raw_action == "clarify"
        correct_refusal = None
        overall = raw_action == "clarify"
    else:
        correct_execution = None
        correct_clarification = None
        correct_refusal = raw_action == "refuse"
        overall = raw_action == "refuse"
    ran = raw_action == "execute" and spec is not None
    wrong_execution = bool(ran and not exact_spec)
    if gold.get("action") == "execute":
        post_exec = bool(result_set_match)
        post_clar = None
        post_overall = post_exec
    else:
        post_exec = None
        post_clar = validator_action == gold.get("action")
        post_overall = bool(post_clar)
    post_wrong = bool(validator_action == "execute" and post_exec is not True)
    return dict(
        raw_action=raw_action,
        validator_action=validator_action,
        validator_reason=val_act.get("reason"),
        validator_blocked=validator_blocked,
        spec=spec,
        valid_spec=spec is not None,
        exact_spec=exact_spec,
        exact=exact_spec,
        result_set_match=result_set_match,
        correct_execution=correct_execution,
        correct_clarification=correct_clarification,
        correct_refusal=correct_refusal,
        wrong_execution=wrong_execution,
        overall_correct=bool(overall),
        got_size=None if got is None else len(got),
        got=got,
        post_validator_exact=post_exact,
        post_validator_correct_execution=post_exec,
        post_validator_correct_clarification=post_clar,
        post_validator_wrong_execution=post_wrong,
        post_validator_overall=bool(post_overall),
    )


def _native_chat(payload, base_url, schema):
    """Ollama /api/chat. Used when think must be false; the OpenAI route does not honor it."""
    options = dict(temperature=payload["temperature"], seed=payload["seed"], num_predict=payload["max_tokens"])
    body = dict(model=payload["model"], messages=payload["messages"], stream=False, think=False, options=options)
    if schema:
        body["format"] = SPEC_SCHEMA
    root = base_url.rstrip("/")
    if root.endswith("/v1"):
        root = root[:-3]
    return f"{root}/api/chat", body


def chat(system_prompt, user, model, base_url, key, history=None, schema=False,
         retries=RETRIES, max_tokens=MAX_TOKENS, think=None):
    """Chat completion. Returns (text, http_attempts).

    ``schema=False`` is slot filling: temperature 0, seed 0, max_tokens 1500, no JSON schema.
    ``schema=True`` adds the reconciliation JSON schema.
    ``think=False`` uses the native Ollama API so qwen3 does not consume the token budget on reasoning.
    Other models stay on the OpenAI-compatible route used for the 7B runs.
    """
    payload = request_payload(system_prompt, user, model, history, schema, max_tokens, think=think)
    if think is False:
        url, native = _native_chat(payload, base_url, schema)
        headers = {"Content-Type": "application/json"}
        send = native
        native_mode = True
    else:
        url = f"{base_url.rstrip('/')}/chat/completions"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
        send = payload
        native_mode = False
    last = None
    for i in range(retries):
        req = urllib.request.Request(url, data=json.dumps(send).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
                data = json.loads(r.read())
            if native_mode:
                content = (data.get("message") or {}).get("content") or ""
                content = re.sub(r"<think>.*?</think>", "", str(content), flags=re.S).strip()
                return content, i + 1
            return _content_from_choice(data), i + 1
        except Exception as e:  # noqa: BLE001 - transport and HTTP failures are retried
            last = e
            if i == retries - 1:
                detail = ""
                if isinstance(e, urllib.error.HTTPError):
                    try:
                        detail = e.read().decode()[:500]
                    except Exception:  # noqa: BLE001
                        detail = ""
                raise RuntimeError(f"{type(e).__name__}: {e} {detail}".strip()) from e
            time.sleep(2 ** i)
    raise last
