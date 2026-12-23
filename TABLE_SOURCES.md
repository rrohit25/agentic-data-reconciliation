# Table sources

Every sha256 is of the file bytes. Historical tables in the manuscript were audited against the `results/` JSONL and were not regenerated here. The revision tables are emitted by `ieee_access_latex/tools/build_tables.py` into `ieee_access_latex/generated/revision_tables.tex`.

| File | sha256 | Used for |
| --- | --- | --- |
| `revision/E1/human.jsonl` | `01f6829489148afde44b2e4252f4d54f6808a8249095b217f6de1fc4a3e1f702` | Revision table input. |
| `revision/E1/template.jsonl` | `cdecfe89509080a5236b24ba3f3d0fb4f43b79ee2ae06430b67ded10c067485a` | Revision table input. |
| `revision/E1/pilot.jsonl` | `bc6978dee59bbd20ef347992ed8c88d9f8198a7b18adc2f32936c4ffc3e9dbd1` | Revision table input. |
| `revision/E1/RESULTS.md` | `f362131db983a07883a978136f83c0ec4850ea27581291aeb623ec7ab8aa279e` | Revision table input. |
| `revision/E1/LARGER_MODEL_FAIRNESS.md` | `8fbcaf8e47a98c0550524a71d49cf7d31e481566dad1b5a09f32e0ee41784849` | Revision table input. |
| `revision/E1/cap4096_json/human.jsonl` | `dab92feb2c07dfea2ca199cbafebef65a0caba60ee36cb01e8a989012f5733b5` | Revision table input. |
| `revision/E1/cap4096_json/template.jsonl` | `7ed11eea39ecb7f201120a6b5f0eea4e332a684c91f1546b65d7ed3e65e83a7c` | Revision table input. |
| `revision/E1/cap4096_json/run_manifest.json` | `c1ad99a6a1b1cf0fa82fdd6eb82a2aadf3cda0ac76605057122006033741ad4c` | Revision table input. |
| `revision/E2/e2.jsonl` | `613e4f169abe2836af5b53f588556606a2650b54e1182af2379848cc22090d1f` | Revision table input. |
| `revision/E2/MV_COMPARISON.md` | `a67c5d91e4185cc63c2e309d021312d5101f5f59fbfaab5187d43a2a4b930c88` | Revision table input. |
| `revision/E2/E2.md` | `f758197dfd1c2f18e0871b386055a93cd352fc10b0871d18ace1377a2465ea2c` | Revision table input. |
| `revision/E4/e4.jsonl` | `51650f87766e3f27477b31c2aebc225098aa158b974e94510eccb2392631d285` | Revision table input. |
| `revision/E4/E4.md` | `75d6b8594b9630d052d7501689794fd9c6a6c7f1a43e352f04a2de84e9d89ad0` | Revision table input. |
| `revision/E6_E7_results.md` | `301ee49aec434c5d6d80399a40ac725994e1ce28da853937ae96f8f0a7b475ca` | Revision table input. |
| `revision/refinement_guard_fix.json` | `24ce2922aeec0b83370f7eaaaa94247284cb85c310492722c87f8c9510ca1741` | Revision table input. |
| `revision/infra/runs/E8_10M_SUMMARY.md` | `5cfa4b8dd98343f105b428c46d47200a0a36efaab9188603c7d160a703d3fb9f` | Revision table input. |
| `revision/infra/runs/e8_10m_s7/results/e8_10m_s7/e8_e8_10m_s7_seed7.jsonl` | `aa55451f07a133ee096edc3e6e5afb56e5d5a3d5a1a079e20ddc438ffc623c95` | Revision table input. |
| `revision/infra/runs/e8_10m_s7/results/e8_10m_s7/e8_e8_10m_s7_seed7.completion.json` | `19583fe291e2c32073811d901f531d3b796f4878dde28c2fe09c6daed98fde22` | Revision table input. |
| `revision/infra/runs/e8_10m_s8/results/e8_10m_s8/e8_e8_10m_s8_seed8.jsonl` | `ca1056efcc408aff9cd4e495c707a9599a55e2f01ab1755759e2d880db1694a4` | Revision table input. |
| `revision/infra/runs/e8_10m_s8/results/e8_10m_s8/e8_e8_10m_s8_seed8.completion.json` | `57dd3ba09a5bfcb7dbb6e9f8b8d3f8d71b72fd6ce2a30d75b26be05edcb8e8e6` | Revision table input. |
| `revision/infra/runs/e8_10m_s9/results/e8_10m_s9/e8_e8_10m_s9_seed9.jsonl` | `1b3209fa91bc7338a6ebe12e3e87bd6f725a3c28613fca4e07ef01cf6d7b8cf3` | Revision table input. |
| `revision/infra/runs/e8_10m_s9/results/e8_10m_s9/e8_e8_10m_s9_seed9.completion.json` | `8465c759f4e0ebb57593644cf47eaded24c6a3285de6b2152cae63e51dcb10f5` | Revision table input. |
| `revision/review/CODE_REVIEW.md` | `40aeb058798ebcd7ac63557e4e08e2af2b3672cb6f20ab5ce5c2d3c9ba0a38ae` | Revision table input. |
| `results/perf.jsonl` | `eb4a40c1f44bcb8c503fb4fd5b863025be721a48114d42893add4dc3a849504c` | Tables 4--7 (planted counts, turn-1 ratios, follow-ups, latency). Audited; not rewritten by this script. |
| `results/spark.jsonl` | `a1b128b498c58ba5e04ccc505f61dab56e419c92ca14381658b1ded48aae2e9d` | Tables 8--9, single-host Spark, seed 7. |
| `results/spark_gcp.jsonl` | `a480f5d49f14e8e7bedb5e5b3bc10c1d0f5dfe6141aac08ed1c1df0c8b9b40fc` | Table 10 warm 1M and retail rows, seed 7. |
| `results/spark_gcp_large.jsonl` | `5c50cd6a59d8e2264e8ab56714a590ccefcf665ad613b535b3b23802755068c3` | Table 10 10M rows, seed 7, sessions 0 and 1. |
| `results/h4.jsonl` | `0879386d8f44ae7eb7b16be3fad280250a2b7a1be322b663a6511c3de0ecab89` | Table 11 medium bound sweep. |
| `results/h4_large.jsonl` | `8f3513de765aa780d52fc78769d8f82b15f2a2179e3b49457e18612ea28f3212` | Table 11 large bound sweep. |
| `results/h4_robust.jsonl` | `f56116b55d17dee482246688ea63d57bcbed7bd6a1b5207aae847e0e5776a1e3` | Table 12 heavy tail, seeds 7, 8, and 9. |
| `results/adversarial.jsonl` | `922c4790f86ca5c63378a094cec03c7b89ecfade07536b01e9c3144ea7a11b06` | Drift paragraph and Figure 2. |
| `results/datadiff.jsonl` | `4c4677fa2d3207004e1888745fbc7e76f357c192f86480e7fecdee6e3c67afd0` | Table 13. |
| `results/scaling.jsonl` | `9803972945cf13366200fcc3d95648592a1174dad651275b174998980254b8d6` | Figure 5 worker sweep, seed 7, three systems. |
| `results/h1_qwen.jsonl` | `13ad89deb1f825b8c2f01a94dc1aaa6b23fc7986313c5699c4a0443fdc5c82f0` | Tables 14--16, qwen2.5-coder generated suite. Other model files are the same study. |
| `results/h1_human_qwen.jsonl` | `cc81680699d7418839a1d8b56052d6af31ed072632dab9ae7c54c46421b02078` | Table 17 author-written suite. Not the structured-output rescore. |

E3 has no result file and stays pending. Table 19 is scored from the `qwen3:30b-a3b` rows in `revision/E1/human.jsonl` and `revision/E1/template.jsonl` (cap 1,500, schema on structured output only) and from `revision/E1/cap4096_json/` (cap 4,096, schema on both front ends). The 7B rows in the same human and template files remain Table 18.
