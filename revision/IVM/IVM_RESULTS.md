# Local partition-level incremental view

Local emulator run. No cloud job. Workload 1,000,000 rows, 2 destinations, seeds 7, 11, and 19. Agreement on the session turns is exact residue equality with a fresh always-rerun execution. The cross-partition fixture is scored against a key join, because a partition-local rerun misses a destination row stored in another hour.

| Scenario | Arm | Mean wall s | Mean rows examined | Mean scan MB | Agree |
| --- | --- | ---: | ---: | ---: | --- |
| Initial | Incremental view | 0.046 | 3,682,346 | 95.462 | 3/3 |
| Initial | Full-refresh view | 0.033 | 3,682,346 | 95.462 | 3/3 |
| Initial | Record plus reuse | 0.146 | 3,682,346 | 95.589 | 3/3 |
| Initial | Proposed digest | 0.049 | 3,814,681 | 12.227 | 3/3 |
| Narrowing | Incremental view | 0.000 | 0 | 0.000 | 9/9 |
| Narrowing | Full-refresh view | 0.000 | 0 | 0.000 | 9/9 |
| Narrowing | Record plus reuse | 0.000 | 0 | 0.000 | 9/9 |
| Narrowing | Proposed digest | 0.000 | 0 | 0.000 | 9/9 |
| Destination update | Incremental view | 0.021 | 1,841,375 | 27.607 | 3/3 |
| Destination update | Full-refresh view | 0.013 | 1,841,375 | 27.607 | 3/3 |
| Destination update | Record plus reuse | 0.080 | 575,791 | 14.927 | 3/3 |
| Destination update | Proposed digest | 0.015 | 594,075 | 3.310 | 3/3 |
| Widened delay bound | Incremental view | 0.002 | 81,717 | 1.219 | 3/3 |
| Widened delay bound | Full-refresh view | 0.012 | 1,841,240 | 27.603 | 3/3 |
| Widened delay bound | Record plus reuse | 0.003 | 81,717 | 2.121 | 3/3 |
| Widened delay bound | Proposed digest | 0.003 | 81,717 | 2.121 | 3/3 |
| Tightened delay bound | Incremental view | 0.002 | 75,134 | 1.121 | 3/3 |
| Tightened delay bound | Full-refresh view | 0.004 | 587,397 | 8.802 | 3/3 |
| Tightened delay bound | Record plus reuse | 0.002 | 30,928 | 0.804 | 3/3 |
| Tightened delay bound | Proposed digest | 0.002 | 31,265 | 0.653 | 3/3 |

Cross-partition fixture, key-join agreement: incremental view false on the initial turn and after the destination update; full-refresh view false on both; record plus reuse true on both; proposed digest true on both. The incremental view and the full-refresh view match a partition-local rerun and miss the destination row stored in another hour. Class F1 on the co-partitioned session turns is 1.000 for every arm.
