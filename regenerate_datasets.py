#!/usr/bin/env python3
"""The large inputs are not in this repository. This script rebuilds them.

It does not download a dataset and it does not call a cloud API.

The NL store used by the question runners is nl/recon.sqlite. The copy used
for the paper runs is about 282 MB, so it is omitted. From the repository
root, with this tree on PYTHONPATH:

    PYTHONPATH=. python run_h1.py --rebuild-db

That writes nl/recon.sqlite from the generator in recon/. A rebuilt store is
a fresh sample. The published measurements are the jsonl files under results/
and revision/, not a newly generated database.

The distributed inputs (Parquet and Kafka) are produced by the same driver
that ran the paper experiments:

    PYTHONPATH=. python spark_recon.py --phase generate --help

Pass the workload, seed, and output directory you intend to measure. The
recorded 10-million-row runs are the jsonl files under
revision/infra/runs/e8_10m_s7, e8_10m_s8, and e8_10m_s9. Regenerating inputs
does not reproduce those timing rows; those files are the measurements.

Set E8_PROJECT to your own GCP project before any launcher script. This
repository does not contain a project id, a stage key, or a service account.
