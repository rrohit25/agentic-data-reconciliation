# E3 conversation run

Questions: `revision/E3_kit/incoming`.
History on later turns is that method's own previous reply, not the gold label.
A turn succeeds when the raw action matches a clarify or refuse label, or the executed specification matches an execute label exactly.
Validator-blocked means the model said execute and the catalog gate refused to run it. That is not a clarification.
Wall clock: 21070.9s.

## Per turn

| conversation | turn | method | gold | raw action | raw clarification | validator-blocked | refusal | wrong execution | turn success |
|---|---:|---|---|---|---:|---:|---:|---:|---:|
| W01-C01 | 1 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C01 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C01 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C01 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C01 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C01 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C02 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C02 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C02 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C02 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C02 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C02 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C03 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C03 | 1 | structured | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| W01-C03 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C03 | 2 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| W01-C03 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C03 | 3 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| W01-C04 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C04 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C04 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C04 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C04 | 3 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C04 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C05 | 1 | slot | refuse | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C05 | 1 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| W01-C05 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C05 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C06 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C06 | 1 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| W01-C06 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C06 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C06 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C06 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C07 | 1 | slot | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| W01-C07 | 1 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| W01-C07 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C07 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C08 | 1 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C08 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C08 | 2 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C08 | 2 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| W01-C08 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C08 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C09 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C09 | 1 | structured | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| W01-C09 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C09 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C09 | 3 | slot | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| W01-C09 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C10 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C10 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C10 | 2 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C10 | 2 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| W01-C10 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C10 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C11 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C11 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C11 | 2 | slot | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| W01-C11 | 2 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| W01-C12 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C12 | 1 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| W01-C12 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C12 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C13 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C13 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C13 | 2 | slot | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| W01-C13 | 2 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| W01-C13 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C13 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C14 | 1 | slot | refuse | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C14 | 1 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| W01-C14 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C14 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C15 | 1 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C15 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C15 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| W01-C15 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C15 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| W01-C15 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c01 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c01 | 1 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w1-c01 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c01 | 2 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w1-c01 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c01 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c02 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c02 | 1 | structured | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| w1-c02 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c02 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c02 | 3 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c02 | 3 | structured | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| w1-c03 | 1 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c03 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c03 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c03 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c03 | 3 | slot | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c03 | 3 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c04 | 1 | slot | refuse | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c04 | 1 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| w1-c04 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c04 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c05 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c05 | 1 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w1-c05 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c05 | 2 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w1-c05 | 3 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c05 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c05 | 4 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c05 | 4 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c06 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c06 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c06 | 2 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c06 | 2 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c06 | 3 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c06 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c07 | 1 | slot | refuse | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c07 | 1 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| w1-c07 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c07 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c08 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c08 | 1 | structured | clarify | refuse | 0 | 0 | 1 | 0 | 0 |
| w1-c08 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c08 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c08 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c08 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c09 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c09 | 1 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w1-c09 | 2 | slot | clarify | refuse | 0 | 0 | 1 | 0 | 0 |
| w1-c09 | 2 | structured | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| w1-c09 | 3 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c09 | 3 | structured | execute | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c10 | 1 | slot | refuse | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c10 | 1 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| w1-c10 | 2 | slot | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| w1-c10 | 2 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| w1-c11 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c11 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c11 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c11 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c11 | 3 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c11 | 3 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c12 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c12 | 1 | structured | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| w1-c12 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c12 | 2 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w1-c12 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c12 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c13 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c13 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c13 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c13 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c13 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c13 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c14 | 1 | slot | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c14 | 1 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c14 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c14 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c14 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c14 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c15 | 1 | slot | refuse | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c15 | 1 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| w1-c15 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c15 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c16 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c16 | 1 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w1-c16 | 2 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c16 | 2 | structured | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| w1-c16 | 3 | slot | execute | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c16 | 3 | structured | execute | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c17 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c17 | 1 | structured | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| w1-c17 | 2 | slot | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w1-c17 | 2 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w1-c17 | 3 | slot | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w1-c17 | 3 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w1-c18 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c18 | 1 | structured | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| w1-c18 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c18 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c18 | 3 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c18 | 3 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c19 | 1 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c19 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c19 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c19 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c20 | 1 | slot | refuse | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c20 | 1 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| w1-c20 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c20 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c20 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c20 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c21 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c21 | 1 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c21 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c21 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c22 | 1 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c22 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c22 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c22 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c22 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c22 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c23 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c23 | 1 | structured | clarify | execute | 0 | 1 | 0 | 0 | 0 |
| w1-c23 | 2 | slot | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w1-c23 | 2 | structured | execute | execute | 0 | 0 | 0 | 1 | 0 |
| w1-c24 | 1 | slot | refuse | unparseable | 0 | 0 | 0 | 0 | 0 |
| w1-c24 | 1 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| w1-c24 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w1-c24 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w2-c37 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w2-c37 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w2-c37 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w2-c37 | 2 | structured | execute | execute | 0 | 0 | 0 | 1 | 0 |
| w2-c37 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w2-c37 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w2-c38 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w2-c38 | 1 | structured | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| w2-c38 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w2-c38 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w2-c39 | 1 | slot | refuse | unparseable | 0 | 0 | 0 | 0 | 0 |
| w2-c39 | 1 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| w2-c39 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w2-c39 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w2-c40 | 1 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w2-c40 | 1 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w2-c40 | 2 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w2-c40 | 2 | structured | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| w2-c40 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w2-c40 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w2-c41 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w2-c41 | 1 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w2-c41 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w2-c41 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w2-c42 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w2-c42 | 1 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w2-c42 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w2-c42 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c43 | 1 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c43 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c43 | 2 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w3-c43 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c43 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c43 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c44 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w3-c44 | 1 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w3-c44 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c44 | 2 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c44 | 3 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w3-c44 | 3 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w3-c45 | 1 | slot | refuse | unparseable | 0 | 0 | 0 | 0 | 0 |
| w3-c45 | 1 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| w3-c45 | 2 | slot | refuse | unparseable | 0 | 0 | 0 | 0 | 0 |
| w3-c45 | 2 | structured | refuse | refuse | 0 | 0 | 1 | 0 | 1 |
| w3-c45 | 3 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w3-c45 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c46 | 1 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w3-c46 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c46 | 2 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w3-c46 | 2 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w3-c46 | 3 | slot | execute | unparseable | 0 | 0 | 0 | 0 | 0 |
| w3-c46 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c47 | 1 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w3-c47 | 1 | structured | clarify | clarify | 1 | 0 | 0 | 0 | 1 |
| w3-c47 | 2 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c47 | 2 | structured | execute | clarify | 1 | 0 | 0 | 0 | 0 |
| w3-c48 | 1 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c48 | 1 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c48 | 2 | slot | clarify | unparseable | 0 | 0 | 0 | 0 | 0 |
| w3-c48 | 2 | structured | clarify | execute | 0 | 0 | 0 | 1 | 0 |
| w3-c48 | 3 | slot | execute | execute | 0 | 0 | 0 | 0 | 1 |
| w3-c48 | 3 | structured | execute | execute | 0 | 0 | 0 | 0 | 1 |

## Per conversation

Whole-conversation success means every turn succeeded for that method.

| conversation | method | turns | success | wrong executions | raw clarifications | validator-blocked | refusals |
|---|---|---:|---:|---:|---:|---:|---:|
| W01-C01 | slot | 3 | 1 | 0 | 0 | 0 | 0 |
| W01-C01 | structured | 3 | 1 | 0 | 0 | 0 | 0 |
| W01-C02 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| W01-C02 | structured | 3 | 1 | 0 | 0 | 0 | 0 |
| W01-C03 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| W01-C03 | structured | 3 | 0 | 0 | 3 | 0 | 0 |
| W01-C04 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| W01-C04 | structured | 3 | 1 | 0 | 0 | 0 | 0 |
| W01-C05 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| W01-C05 | structured | 2 | 1 | 0 | 0 | 0 | 1 |
| W01-C06 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| W01-C06 | structured | 3 | 0 | 1 | 0 | 0 | 0 |
| W01-C07 | slot | 2 | 0 | 1 | 0 | 0 | 0 |
| W01-C07 | structured | 2 | 0 | 1 | 0 | 0 | 0 |
| W01-C08 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| W01-C08 | structured | 3 | 0 | 1 | 0 | 0 | 0 |
| W01-C09 | slot | 3 | 0 | 0 | 1 | 0 | 0 |
| W01-C09 | structured | 3 | 1 | 0 | 1 | 0 | 0 |
| W01-C10 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| W01-C10 | structured | 3 | 0 | 1 | 0 | 0 | 0 |
| W01-C11 | slot | 2 | 0 | 0 | 0 | 0 | 1 |
| W01-C11 | structured | 2 | 1 | 0 | 0 | 0 | 1 |
| W01-C12 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| W01-C12 | structured | 2 | 0 | 1 | 0 | 0 | 0 |
| W01-C13 | slot | 3 | 0 | 0 | 1 | 0 | 0 |
| W01-C13 | structured | 3 | 0 | 1 | 0 | 0 | 0 |
| W01-C14 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| W01-C14 | structured | 2 | 1 | 0 | 0 | 0 | 1 |
| W01-C15 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| W01-C15 | structured | 3 | 1 | 0 | 0 | 0 | 0 |
| w1-c01 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w1-c01 | structured | 3 | 0 | 0 | 2 | 0 | 0 |
| w1-c02 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w1-c02 | structured | 3 | 1 | 0 | 2 | 0 | 0 |
| w1-c03 | slot | 3 | 0 | 1 | 0 | 0 | 0 |
| w1-c03 | structured | 3 | 0 | 1 | 0 | 0 | 0 |
| w1-c04 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| w1-c04 | structured | 2 | 1 | 0 | 0 | 0 | 1 |
| w1-c05 | slot | 4 | 0 | 0 | 0 | 0 | 0 |
| w1-c05 | structured | 4 | 0 | 1 | 2 | 0 | 0 |
| w1-c06 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w1-c06 | structured | 3 | 0 | 1 | 0 | 0 | 0 |
| w1-c07 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| w1-c07 | structured | 2 | 1 | 0 | 0 | 0 | 1 |
| w1-c08 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w1-c08 | structured | 3 | 0 | 0 | 0 | 0 | 1 |
| w1-c09 | slot | 3 | 0 | 0 | 0 | 0 | 1 |
| w1-c09 | structured | 3 | 0 | 1 | 2 | 0 | 0 |
| w1-c10 | slot | 2 | 0 | 0 | 0 | 0 | 1 |
| w1-c10 | structured | 2 | 1 | 0 | 0 | 0 | 2 |
| w1-c11 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w1-c11 | structured | 3 | 0 | 1 | 0 | 0 | 0 |
| w1-c12 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w1-c12 | structured | 3 | 0 | 0 | 2 | 0 | 0 |
| w1-c13 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w1-c13 | structured | 3 | 1 | 0 | 0 | 0 | 0 |
| w1-c14 | slot | 3 | 0 | 1 | 0 | 0 | 0 |
| w1-c14 | structured | 3 | 0 | 1 | 0 | 0 | 0 |
| w1-c15 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| w1-c15 | structured | 2 | 1 | 0 | 0 | 0 | 1 |
| w1-c16 | slot | 3 | 0 | 1 | 0 | 0 | 0 |
| w1-c16 | structured | 3 | 0 | 1 | 2 | 0 | 0 |
| w1-c17 | slot | 3 | 0 | 0 | 2 | 0 | 0 |
| w1-c17 | structured | 3 | 0 | 0 | 3 | 0 | 0 |
| w1-c18 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w1-c18 | structured | 3 | 0 | 1 | 1 | 0 | 0 |
| w1-c19 | slot | 2 | 1 | 0 | 0 | 0 | 0 |
| w1-c19 | structured | 2 | 1 | 0 | 0 | 0 | 0 |
| w1-c20 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w1-c20 | structured | 3 | 1 | 0 | 0 | 0 | 1 |
| w1-c21 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| w1-c21 | structured | 2 | 0 | 1 | 0 | 0 | 0 |
| w1-c22 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w1-c22 | structured | 3 | 1 | 0 | 0 | 0 | 0 |
| w1-c23 | slot | 2 | 0 | 0 | 1 | 0 | 0 |
| w1-c23 | structured | 2 | 0 | 1 | 0 | 1 | 0 |
| w1-c24 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| w1-c24 | structured | 2 | 1 | 0 | 0 | 0 | 1 |
| w2-c37 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w2-c37 | structured | 3 | 0 | 1 | 0 | 0 | 0 |
| w2-c38 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| w2-c38 | structured | 2 | 1 | 0 | 1 | 0 | 0 |
| w2-c39 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| w2-c39 | structured | 2 | 1 | 0 | 0 | 0 | 1 |
| w2-c40 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w2-c40 | structured | 3 | 0 | 0 | 2 | 0 | 0 |
| w2-c41 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| w2-c41 | structured | 2 | 0 | 1 | 0 | 0 | 0 |
| w2-c42 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| w2-c42 | structured | 2 | 0 | 1 | 0 | 0 | 0 |
| w3-c43 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w3-c43 | structured | 3 | 1 | 0 | 0 | 0 | 0 |
| w3-c44 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w3-c44 | structured | 3 | 0 | 2 | 0 | 0 | 0 |
| w3-c45 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w3-c45 | structured | 3 | 1 | 0 | 0 | 0 | 2 |
| w3-c46 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w3-c46 | structured | 3 | 0 | 1 | 0 | 0 | 0 |
| w3-c47 | slot | 2 | 0 | 0 | 0 | 0 | 0 |
| w3-c47 | structured | 2 | 0 | 0 | 2 | 0 | 0 |
| w3-c48 | slot | 3 | 0 | 0 | 0 | 0 | 0 |
| w3-c48 | structured | 3 | 0 | 1 | 0 | 0 | 0 |

**slot** whole-conversation success: 2/51.
**structured** whole-conversation success: 22/51.

