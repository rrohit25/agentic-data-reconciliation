# Scripted conversations and label sensitivity

The four writers produced 51 conversations with 136 turns. The fifth contributor annotated ten of these conversations using only the instructions and question text. Six of eight brief non-execution explanations matched exactly. They are excluded from the agreement and model scores. The three class or delay corrections preceded model evaluation and do not affect the overlap. Each subsequent user request is fixed. Conditioning on prior replies introduces dependence within a conversation.

The original writer labels and the frozen evaluation labels are compared below using the same responses. The frozen evaluation labels define the paper results. These are paired comparisons, not additional independent observations.

| Model | Mode | Labels | Exact of 90 | Keys of 90 | Turns of 136 | Complete of 51 |
|---|---|---|---:|---:|---:|---:|
| 7B | slot | original | 79 | 82 | 92 | 17 |
| 7B | slot | final | 78 | 79 | 91 | 17 |
| 7B | structured | original | 81 | 86 | 93 | 17 |
| 7B | structured | final | 80 | 83 | 92 | 17 |
| 30B | slot | original | 45 | 45 | 48 | 2 |
| 30B | slot | final | 45 | 45 | 48 | 2 |
| 30B | structured | original | 73 | 73 | 98 | 22 |
| 30B | structured | final | 73 | 73 | 98 | 22 |

For 30B we requested think=false and used the native chat endpoint, with only the structured arm receiving the JSON schema. A model may still put prose in the content field. The original scorer extracts from the first opening brace through the last closing brace. A response with several JSON objects may therefore be unparseable. We made no post hoc repairs. The token limit and invalid parse counts can overlap. Long pauses occurred on the host. No inference timing comparison is made.

The same replay on the 272 saved 30B replies produced 140 supported executions, including 44 direct filters. All 140 matched fresh execution, although 22 failed the language task. Of the remaining replies, 5 requested unsupported inputs and 127 did not trigger execution.

For exact settings and per-request finish reasons see qwen3_run.json and qwen3_transport.jsonl. For original 7B settings and the initial label and restoration notes see E3_RESULTS.md.
