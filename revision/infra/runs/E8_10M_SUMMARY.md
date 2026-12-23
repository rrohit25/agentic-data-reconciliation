# E8 10M seeds 7, 8, and 9

Measured on workload `large` (n=10,000,000, n_dests=4), code_sha256 `86d8821b55db8929afdf335b86d63bc6211e18f05050d91a21a14b146a04ef7d`.
`wall_s` is the turn timer. Cache drops sit outside it. `bytes` and `rows_scanned` are the fields on each row.
Means and min/max are across the three seeds for that arm and turn. Cost figures use $2.20/h and are estimates, not invoices.

## Cluster time

| Seed | Launch (PT) | Last create (PT) | Teardown listing (PT) | Create to teardown | Remote poll |
|---|---|---|---|---|---|
| 7 | 13:16:18 | 13:17:50 | 14:00:57 | 43 min 7 sec | 1888 s |
| 8 | 14:02:50 | 14:04:30 | 14:42:48 | 38 min 18 sec | 1639 s |
| 9 | 14:42:57 | 14:44:36 | 15:29:28 | 44 min 52 sec | 2008 s |

Seed 8 plus seed 9 cluster time is 83 min 10 sec, about $3.05 at $2.20/h. No retry was needed.

## Gate

- Seed 7: status PASSED, rows 42, agree_fresh true 42, run_id e8_10m_s7, master spark://10.128.15.204:7077, executors 4, n 10000000, n_dests 4, residue_mismatches {'always_rerun': 0, 'conv_locked': 0, 'full_batch': 0, 'mv_full_refresh': 0, 'proposed': 0, 'proposed_record': 0}, cache values 1, observed ['e8-w1', 'e8-w2', 'e8-w3', 'e8-w4'].
- Seed 8: status PASSED, rows 42, agree_fresh true 42, run_id e8_10m_s8, master spark://10.128.15.209:7077, executors 4, n 10000000, n_dests 4, residue_mismatches {'always_rerun': 0, 'conv_locked': 0, 'full_batch': 0, 'mv_full_refresh': 0, 'proposed': 0, 'proposed_record': 0}, cache values 1, observed ['e8-w1', 'e8-w2', 'e8-w3', 'e8-w4'].
- Seed 9: status PASSED, rows 42, agree_fresh true 42, run_id e8_10m_s9, master spark://10.128.15.214:7077, executors 4, n 10000000, n_dests 4, residue_mismatches {'always_rerun': 0, 'conv_locked': 0, 'full_batch': 0, 'mv_full_refresh': 0, 'proposed': 0, 'proposed_record': 0}, cache values 1, observed ['e8-w1', 'e8-w2', 'e8-w3', 'e8-w4'].

## Arm order

- Seed 7: conv_locked, proposed, proposed_record, always_rerun, mv_full_refresh, full_batch
- Seed 8: proposed, proposed_record, always_rerun, mv_full_refresh, full_batch, conv_locked
- Seed 9: proposed_record, always_rerun, mv_full_refresh, full_batch, conv_locked, proposed

## Per-arm sums

`bytes` here is the sum of the row `bytes` field over the seven turns.

| Arm | Seed 7 wall_s | Seed 8 wall_s | Seed 9 wall_s | Mean wall_s | Min | Max | Seed 7 bytes | Seed 8 bytes | Seed 9 bytes | Mean bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| always_rerun | 120.85 | 113.60 | 133.80 | 122.75 | 113.60 | 133.80 | 4021124560 | 4035600242 | 4016127244 | 4024284015 |
| conv_locked | 124.29 | 105.80 | 137.76 | 122.62 | 105.80 | 137.76 | 4021124560 | 4035600242 | 4016127244 | 4024284015 |
| full_batch | 261.44 | 230.13 | 279.60 | 257.06 | 230.13 | 279.60 | 13374628415 | 13372349320 | 13374685366 | 13373887700 |
| mv_full_refresh | 69.42 | 66.89 | 79.14 | 71.82 | 66.89 | 79.14 | 2551325712 | 2558368213 | 2548707539 | 2552800488 |
| proposed | 122.05 | 117.10 | 139.87 | 126.34 | 117.10 | 139.87 | 86747223 | 86993985 | 83731315 | 85824174 |
| proposed_record | 68.52 | 64.99 | 85.11 | 72.87 | 64.99 | 85.11 | 2329686190 | 2331537867 | 2327059895 | 2329427984 |

Rows scanned, summed the same way:

| Arm | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| always_rerun | 214508033 | 215494417 | 214186469 | 214729640 | 214186469 | 215494417 |
| conv_locked | 214508033 | 215494417 | 214186469 | 214729640 | 214186469 | 215494417 |
| full_batch | 515853649 | 515809424 | 515896130 | 515853068 | 515809424 | 515896130 |
| mv_full_refresh | 116462649 | 116953112 | 116298076 | 116571279 | 116298076 | 116953112 |
| proposed | 3240595 | 3256960 | 3127169 | 3208241 | 3127169 | 3256960 |
| proposed_record | 89756883 | 89841136 | 89663368 | 89753796 | 89663368 | 89841136 |

## Per-turn wall_s

### always_rerun

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 47.36 | 44.44 | 52.35 | 48.05 | 44.44 | 52.35 |
| t2_narrow_amount | 36.94 | 34.96 | 40.68 | 37.53 | 34.96 | 40.68 |
| t3_narrow_dest | 9.84 | 8.59 | 10.61 | 9.68 | 8.59 | 10.61 |
| t4_delay_bound | 10.15 | 9.04 | 10.87 | 10.02 | 9.04 | 10.87 |
| t5_after_update | 9.00 | 8.91 | 11.49 | 9.80 | 8.91 | 11.49 |
| t6_narrow_hours | 3.72 | 3.80 | 3.76 | 3.76 | 3.72 | 3.80 |
| t7_tighter_bound | 3.85 | 3.86 | 4.04 | 3.91 | 3.85 | 4.04 |

### conv_locked

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 52.60 | 43.08 | 53.96 | 49.88 | 43.08 | 53.96 |
| t2_narrow_amount | 36.20 | 31.12 | 44.25 | 37.19 | 31.12 | 44.25 |
| t3_narrow_dest | 8.23 | 7.51 | 9.98 | 8.57 | 7.51 | 9.98 |
| t4_delay_bound | 9.31 | 8.37 | 10.38 | 9.35 | 8.37 | 10.38 |
| t5_after_update | 10.09 | 8.61 | 11.63 | 10.11 | 8.61 | 11.63 |
| t6_narrow_hours | 3.73 | 3.44 | 3.74 | 3.64 | 3.44 | 3.74 |
| t7_tighter_bound | 4.13 | 3.67 | 3.82 | 3.88 | 3.67 | 4.13 |

### full_batch

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 49.67 | 43.83 | 50.20 | 47.90 | 43.83 | 50.20 |
| t2_narrow_amount | 37.03 | 31.29 | 37.70 | 35.34 | 31.29 | 37.70 |
| t3_narrow_dest | 35.58 | 30.34 | 37.11 | 34.35 | 30.34 | 37.11 |
| t4_delay_bound | 34.43 | 30.82 | 38.25 | 34.50 | 30.82 | 38.25 |
| t5_after_update | 35.50 | 31.65 | 39.23 | 35.46 | 31.65 | 39.23 |
| t6_narrow_hours | 33.44 | 31.19 | 39.80 | 34.81 | 31.19 | 39.80 |
| t7_tighter_bound | 35.78 | 31.00 | 37.31 | 34.69 | 31.00 | 37.31 |

### mv_full_refresh

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 46.35 | 44.59 | 52.51 | 47.82 | 44.59 | 52.51 |
| t2_narrow_amount | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| t3_narrow_dest | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| t4_delay_bound | 10.00 | 8.87 | 12.10 | 10.32 | 8.87 | 12.10 |
| t5_after_update | 9.13 | 9.09 | 10.53 | 9.58 | 9.09 | 10.53 |
| t6_narrow_hours | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| t7_tighter_bound | 3.93 | 4.34 | 3.99 | 4.09 | 3.93 | 4.34 |

### proposed

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 94.27 | 93.06 | 108.03 | 98.45 | 93.06 | 108.03 |
| t2_narrow_amount | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| t3_narrow_dest | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| t4_delay_bound | 2.15 | 1.86 | 2.20 | 2.07 | 1.86 | 2.20 |
| t5_after_update | 23.65 | 20.67 | 27.66 | 23.99 | 20.67 | 27.66 |
| t6_narrow_hours | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| t7_tighter_bound | 1.97 | 1.51 | 1.98 | 1.82 | 1.51 | 1.98 |

### proposed_record

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 51.07 | 49.33 | 64.41 | 54.94 | 49.33 | 64.41 |
| t2_narrow_amount | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| t3_narrow_dest | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| t4_delay_bound | 2.15 | 1.95 | 2.86 | 2.32 | 1.95 | 2.86 |
| t5_after_update | 13.21 | 12.03 | 15.33 | 13.52 | 12.03 | 15.33 |
| t6_narrow_hours | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| t7_tighter_bound | 2.08 | 1.67 | 2.51 | 2.09 | 1.67 | 2.51 |

## Per-turn bytes

### always_rerun

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 1909486208 | 1909101067 | 1909530187 | 1909372487 | 1909101067 | 1909530187 |
| t2_narrow_amount | 1104112640 | 1104012523 | 1104199531 | 1104108231 | 1104012523 | 1104199531 |
| t3_narrow_dest | 276104934 | 275997467 | 275908519 | 276003640 | 275908519 | 276104934 |
| t4_delay_bound | 276104934 | 275997467 | 275908519 | 276003640 | 275908519 | 276104934 |
| t5_after_update | 276153296 | 276047640 | 275957178 | 276052705 | 275957178 | 276153296 |
| t6_narrow_hours | 89581274 | 97222039 | 87311655 | 91371656 | 87311655 | 97222039 |
| t7_tighter_bound | 89581274 | 97222039 | 87311655 | 91371656 | 87311655 | 97222039 |

### conv_locked

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 1909486208 | 1909101067 | 1909530187 | 1909372487 | 1909101067 | 1909530187 |
| t2_narrow_amount | 1104112640 | 1104012523 | 1104199531 | 1104108231 | 1104012523 | 1104199531 |
| t3_narrow_dest | 276104934 | 275997467 | 275908519 | 276003640 | 275908519 | 276104934 |
| t4_delay_bound | 276104934 | 275997467 | 275908519 | 276003640 | 275908519 | 276104934 |
| t5_after_update | 276153296 | 276047640 | 275957178 | 276052705 | 275957178 | 276153296 |
| t6_narrow_hours | 89581274 | 97222039 | 87311655 | 91371656 | 87311655 | 97222039 |
| t7_tighter_bound | 89581274 | 97222039 | 87311655 | 91371656 | 87311655 | 97222039 |

### full_batch

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 1909486208 | 1909101067 | 1909530187 | 1909372487 | 1909101067 | 1909530187 |
| t2_narrow_amount | 1909486208 | 1909101067 | 1909530187 | 1909372487 | 1909101067 | 1909530187 |
| t3_narrow_dest | 1909486208 | 1909101067 | 1909530187 | 1909372487 | 1909101067 | 1909530187 |
| t4_delay_bound | 1909486208 | 1909101067 | 1909530187 | 1909372487 | 1909101067 | 1909530187 |
| t5_after_update | 1912227861 | 1911981684 | 1912188206 | 1912132584 | 1911981684 | 1912227861 |
| t6_narrow_hours | 1912227861 | 1911981684 | 1912188206 | 1912132584 | 1911981684 | 1912227861 |
| t7_tighter_bound | 1912227861 | 1911981684 | 1912188206 | 1912132584 | 1911981684 | 1912227861 |

### mv_full_refresh

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 1909486208 | 1909101067 | 1909530187 | 1909372487 | 1909101067 | 1909530187 |
| t2_narrow_amount | 0 | 0 | 0 | 0 | 0 | 0 |
| t3_narrow_dest | 0 | 0 | 0 | 0 | 0 | 0 |
| t4_delay_bound | 276104934 | 275997467 | 275908519 | 276003640 | 275908519 | 276104934 |
| t5_after_update | 276153296 | 276047640 | 275957178 | 276052705 | 275957178 | 276153296 |
| t6_narrow_hours | 0 | 0 | 0 | 0 | 0 | 0 |
| t7_tighter_bound | 89581274 | 97222039 | 87311655 | 91371656 | 87311655 | 97222039 |

### proposed

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 32510232 | 33498916 | 31052101 | 32353750 | 31052101 | 33498916 |
| t2_narrow_amount | 0 | 0 | 0 | 0 | 0 | 0 |
| t3_narrow_dest | 0 | 0 | 0 | 0 | 0 | 0 |
| t4_delay_bound | 21895771 | 22750981 | 20968892 | 21871881 | 20968892 | 22750981 |
| t5_after_update | 20145443 | 20955007 | 19278580 | 20126343 | 19278580 | 20955007 |
| t6_narrow_hours | 0 | 0 | 0 | 0 | 0 | 0 |
| t7_tighter_bound | 12195777 | 9789081 | 12431742 | 11472200 | 9789081 | 12431742 |

### proposed_record

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 1912017840 | 1911493963 | 1912016747 | 1911842850 | 1911493963 | 1912017840 |
| t2_narrow_amount | 0 | 0 | 0 | 0 | 0 | 0 |
| t3_narrow_dest | 0 | 0 | 0 | 0 | 0 | 0 |
| t4_delay_bound | 21895771 | 22750981 | 20968892 | 21871881 | 20968892 | 22750981 |
| t5_after_update | 383576802 | 387503842 | 381642514 | 384241053 | 381642514 | 387503842 |
| t6_narrow_hours | 0 | 0 | 0 | 0 | 0 | 0 |
| t7_tighter_bound | 12195777 | 9789081 | 12431742 | 11472200 | 9789081 | 12431742 |

## Per-turn rows_scanned

### always_rerun

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 73647556 | 73639049 | 73655129 | 73647245 | 73639049 | 73655129 |
| t2_narrow_amount | 73647556 | 73639049 | 73655129 | 73647245 | 73639049 | 73655129 |
| t3_narrow_dest | 18415227 | 18409516 | 18407636 | 18410793 | 18407636 | 18415227 |
| t4_delay_bound | 18415227 | 18409516 | 18407636 | 18410793 | 18407636 | 18415227 |
| t5_after_update | 18417265 | 18411807 | 18409683 | 18412918 | 18409683 | 18417265 |
| t6_narrow_hours | 5982601 | 6492740 | 5825628 | 6100323 | 5825628 | 6492740 |
| t7_tighter_bound | 5982601 | 6492740 | 5825628 | 6100323 | 5825628 | 6492740 |

### conv_locked

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 73647556 | 73639049 | 73655129 | 73647245 | 73639049 | 73655129 |
| t2_narrow_amount | 73647556 | 73639049 | 73655129 | 73647245 | 73639049 | 73655129 |
| t3_narrow_dest | 18415227 | 18409516 | 18407636 | 18410793 | 18407636 | 18415227 |
| t4_delay_bound | 18415227 | 18409516 | 18407636 | 18410793 | 18407636 | 18415227 |
| t5_after_update | 18417265 | 18411807 | 18409683 | 18412918 | 18409683 | 18417265 |
| t6_narrow_hours | 5982601 | 6492740 | 5825628 | 6100323 | 5825628 | 6492740 |
| t7_tighter_bound | 5982601 | 6492740 | 5825628 | 6100323 | 5825628 | 6492740 |

### full_batch

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 73647556 | 73639049 | 73655129 | 73647245 | 73639049 | 73655129 |
| t2_narrow_amount | 73647556 | 73639049 | 73655129 | 73647245 | 73639049 | 73655129 |
| t3_narrow_dest | 73647556 | 73639049 | 73655129 | 73647245 | 73639049 | 73655129 |
| t4_delay_bound | 73647556 | 73639049 | 73655129 | 73647245 | 73639049 | 73655129 |
| t5_after_update | 73754475 | 73751076 | 73758538 | 73754696 | 73751076 | 73758538 |
| t6_narrow_hours | 73754475 | 73751076 | 73758538 | 73754696 | 73751076 | 73758538 |
| t7_tighter_bound | 73754475 | 73751076 | 73758538 | 73754696 | 73751076 | 73758538 |

### mv_full_refresh

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 73647556 | 73639049 | 73655129 | 73647245 | 73639049 | 73655129 |
| t2_narrow_amount | 0 | 0 | 0 | 0 | 0 | 0 |
| t3_narrow_dest | 0 | 0 | 0 | 0 | 0 | 0 |
| t4_delay_bound | 18415227 | 18409516 | 18407636 | 18410793 | 18407636 | 18415227 |
| t5_after_update | 18417265 | 18411807 | 18409683 | 18412918 | 18409683 | 18417265 |
| t6_narrow_hours | 0 | 0 | 0 | 0 | 0 | 0 |
| t7_tighter_bound | 5982601 | 6492740 | 5825628 | 6100323 | 5825628 | 6492740 |

### proposed

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 1151752 | 1196216 | 1098351 | 1148773 | 1098351 | 1196216 |
| t2_narrow_amount | 0 | 0 | 0 | 0 | 0 | 0 |
| t3_narrow_dest | 0 | 0 | 0 | 0 | 0 | 0 |
| t4_delay_bound | 843516 | 876728 | 807649 | 842631 | 807649 | 876728 |
| t5_after_update | 776108 | 807378 | 742590 | 775359 | 742590 | 807378 |
| t6_narrow_hours | 0 | 0 | 0 | 0 | 0 | 0 |
| t7_tighter_bound | 469219 | 376638 | 478579 | 441479 | 376638 | 478579 |

### proposed_record

| Turn | Seed 7 | Seed 8 | Seed 9 | Mean | Min | Max |
|---|---:|---:|---:|---:|---:|---:|
| t1_initial | 73647556 | 73639049 | 73655129 | 73647245 | 73639049 | 73655129 |
| t2_narrow_amount | 0 | 0 | 0 | 0 | 0 | 0 |
| t3_narrow_dest | 0 | 0 | 0 | 0 | 0 | 0 |
| t4_delay_bound | 843516 | 876728 | 807649 | 842631 | 807649 | 876728 |
| t5_after_update | 14796592 | 14948721 | 14722011 | 14822441 | 14722011 | 14948721 |
| t6_narrow_hours | 0 | 0 | 0 | 0 | 0 | 0 |
| t7_tighter_bound | 469219 | 376638 | 478579 | 441479 | 376638 | 478579 |

## Where proposed, proposed_record, and mv_full_refresh win on wall_s

Lowest turn `wall_s` among those three. Turns under 0.01s with 0 bytes and 0 rows scanned are marked as no meaningful time winner. A displayed tie of 0.00s can still differ by a fraction of a millisecond. This comparison is time, not bytes.

### Seed 7

- `t1_initial`: proposed 94.27s, proposed_record 51.07s, mv_full_refresh 46.35s. Lowest: mv_full_refresh.
- `t2_narrow_amount`: proposed 0.00s, proposed_record 0.00s, mv_full_refresh 0.00s. No meaningful time winner: all three are under 0.01s with 0 bytes and 0 rows scanned.
- `t3_narrow_dest`: proposed 0.00s, proposed_record 0.00s, mv_full_refresh 0.00s. No meaningful time winner: all three are under 0.01s with 0 bytes and 0 rows scanned.
- `t4_delay_bound`: proposed 2.15s, proposed_record 2.15s, mv_full_refresh 10.00s. Lowest: proposed_record.
- `t5_after_update`: proposed 23.65s, proposed_record 13.21s, mv_full_refresh 9.13s. Lowest: mv_full_refresh.
- `t6_narrow_hours`: proposed 0.00s, proposed_record 0.00s, mv_full_refresh 0.00s. No meaningful time winner: all three are under 0.01s with 0 bytes and 0 rows scanned.
- `t7_tighter_bound`: proposed 1.97s, proposed_record 2.08s, mv_full_refresh 3.93s. Lowest: proposed.

### Seed 8

- `t1_initial`: proposed 93.06s, proposed_record 49.33s, mv_full_refresh 44.59s. Lowest: mv_full_refresh.
- `t2_narrow_amount`: proposed 0.00s, proposed_record 0.00s, mv_full_refresh 0.00s. No meaningful time winner: all three are under 0.01s with 0 bytes and 0 rows scanned.
- `t3_narrow_dest`: proposed 0.00s, proposed_record 0.00s, mv_full_refresh 0.00s. No meaningful time winner: all three are under 0.01s with 0 bytes and 0 rows scanned.
- `t4_delay_bound`: proposed 1.86s, proposed_record 1.95s, mv_full_refresh 8.87s. Lowest: proposed.
- `t5_after_update`: proposed 20.67s, proposed_record 12.03s, mv_full_refresh 9.09s. Lowest: mv_full_refresh.
- `t6_narrow_hours`: proposed 0.00s, proposed_record 0.00s, mv_full_refresh 0.00s. No meaningful time winner: all three are under 0.01s with 0 bytes and 0 rows scanned.
- `t7_tighter_bound`: proposed 1.51s, proposed_record 1.67s, mv_full_refresh 4.34s. Lowest: proposed.

### Seed 9

- `t1_initial`: proposed 108.03s, proposed_record 64.41s, mv_full_refresh 52.51s. Lowest: mv_full_refresh.
- `t2_narrow_amount`: proposed 0.00s, proposed_record 0.00s, mv_full_refresh 0.00s. No meaningful time winner: all three are under 0.01s with 0 bytes and 0 rows scanned.
- `t3_narrow_dest`: proposed 0.00s, proposed_record 0.00s, mv_full_refresh 0.00s. No meaningful time winner: all three are under 0.01s with 0 bytes and 0 rows scanned.
- `t4_delay_bound`: proposed 2.20s, proposed_record 2.86s, mv_full_refresh 12.10s. Lowest: proposed.
- `t5_after_update`: proposed 27.66s, proposed_record 15.33s, mv_full_refresh 10.53s. Lowest: mv_full_refresh.
- `t6_narrow_hours`: proposed 0.00s, proposed_record 0.00s, mv_full_refresh 0.00s. No meaningful time winner: all three are under 0.01s with 0 bytes and 0 rows scanned.
- `t7_tighter_bound`: proposed 1.98s, proposed_record 2.51s, mv_full_refresh 3.99s. Lowest: proposed.

## Residue agreement

Every copied row has `agree_fresh` true. Completion `residue_mismatches` is 0 for every arm on every seed. That is agreement with the fresh reference inside the run. It is not a comparison of byte counts across seeds.

