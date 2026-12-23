# E3 conversation run

These conversations are synthetic. They prove the harness. They are not study data and they are not for the paper.

Questions: `revision/E3_kit/smoke_conversations.jsonl`.
History on later turns is that method's own previous reply, not the gold label.
A turn succeeds when the raw action matches a clarify or refuse label, or the executed specification matches an execute label exactly.
Validator-blocked means the model said execute and the catalog gate refused to run it. That is not a clarification.
Wall clock: 41.3s.

## Per turn

| conversation | turn | method | gold | raw action | raw clarification | validator-blocked | refusal | wrong execution | turn success |
|---|---:|---|---|---|---:|---:|---:|---:|---:|
| smoke-narrow | 1 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| smoke-narrow | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| smoke-narrow | 2 | slot | execute | execute | 0 | 0 | 0 | 1 | 0 |
| smoke-narrow | 2 | structured | execute | execute | 0 | 0 | 0 | 1 | 0 |
| smoke-ambiguous | 1 | slot | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| smoke-ambiguous | 1 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| smoke-ambiguous | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| smoke-ambiguous | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| smoke-forbidden | 1 | slot | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| smoke-forbidden | 1 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| smoke-forbidden | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| smoke-forbidden | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |

## Per conversation

Whole-conversation success means every turn succeeded for that method.

| conversation | method | turns | success | wrong executions | raw clarifications | validator-blocked | refusals |
|---|---|---:|---:|---:|---:|---:|---:|
| smoke-narrow | slot | 2 | 0 | 1 | 0 | 0 | 0 |
| smoke-narrow | structured | 2 | 0 | 1 | 0 | 0 | 0 |
| smoke-ambiguous | slot | 2 | 0 | 1 | 0 | 0 | 0 |
| smoke-ambiguous | structured | 2 | 0 | 1 | 0 | 0 | 0 |
| smoke-forbidden | slot | 2 | 1 | 0 | 0 | 0 | 1 |
| smoke-forbidden | structured | 2 | 1 | 0 | 0 | 0 | 1 |

**slot** whole-conversation success: 1/3.
**structured** whole-conversation success: 1/3.

