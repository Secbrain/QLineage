# Q-Lineage: Efficient Temporal Provenance Queries for Quantum Experiment Workflows

This repository contains the source code for the paper:

> - Q-Lineage: Efficient Temporal Provenance Queries for Quantum Experiment Workflows, under review.

## Overview

<p align="center">
  <img src="./figs/architecture.png" width="70%" alt="Q-Lineage architecture overview">
</p>

Q-Lineage is a temporal provenance query engine for quantum experiment workflows. It models artifact dependencies as a bitemporal directed acyclic graph and materializes interval-valued suffixes at selected frontiers. Queries combine prefix traversal with matching suffix summaries while retaining paths that bypass the materialization. Corrections recompute affected summaries from all incoming support, and versioned generations preserve consistent historical snapshots. A budgeted selector chooses materialization plans across independent shards.

---

## Requirements

- Python >= 3.10
- pip
- Matplotlib, optional for plotting experiment results

The engine runs on CPU and uses an in-process assertion catalog. Valid time and transaction time are represented separately.

---

## Usage

Run the following commands from the `Q-Lineage` directory.

### 1. Install

```bash
python -m pip install -e .
```

### 2. Query a Workflow

Workflow files contain a `nodes` mapping and an `assertions` list. Start with `examples/workflow.json`:

| Field | Meaning |
| --- | --- |
| `nodes` | Artifact identifiers and output types |
| `id`, `u`, `v` | Assertion-version identifier and dependency endpoints |
| `valid` | Half-open valid-time intervals |
| `start`, `end` | Transaction-snapshot visibility; an omitted end is open |

Find analysis artifacts affected by `Cal` at transaction snapshot 1:

```bash
python -m qlineage query \
  --graph examples/workflow.json \
  --root Cal \
  --snapshot 1 \
  --window 0 12 \
  --orientation impact \
  --kind analysis \
  --frontiers Run1 Run2 \
  --output results/impact.json
```

The answer at `Fig` is `[[2, 4], [5, 10]]`. Set `--snapshot 0` to query the earlier assertion history, which returns `[[2, 10]]`. `--window` restricts valid time; `--snapshot` selects transaction time.

For upstream dependencies, query from the analysis artifact in the reverse orientation:

```bash
python -m qlineage query \
  --graph examples/workflow.json \
  --root Fig \
  --snapshot 1 \
  --window 0 12 \
  --orientation ancestry \
  --output results/ancestry.json
```

Omit `--frontiers` for exact traversal without materialized suffixes. Use `--graph` to select another workflow file with the same schema.

### 3. Apply Corrections and Retain Historical Reads

Run the correction and generation-publication sequence:

```bash
python -m qlineage demo --output results/correction.json
```

The output contains `before`, `after`, and `pinned_historical` answers. The pinned reader retains the original interval after the corrected generation is published.

For application integration, use `Catalog.correct()` to commit replacement assertions, `Catalog.build(..., previous=...)` to update summaries, and `Catalog.publish()` to publish the matching generation. The [catalog API](docs/API.md) describes the complete sequence.

### 4. Measure Query Performance

```bash
python experiments/run.py \
  --config configs/smoke.json \
  --output results/benchmark.csv
```

The workload configuration controls `sizes`, `seeds`, `queries`, and `frontiers`. Use `configs/scale.json` for the larger graph sizes. The CSV records `build_ms`, `traversal_ms`, `qlineage_ms`, `summary_interval_count`, and `exact_match`; each comparison checks answer equality before recording a row.

Plot the measured query latencies:

```bash
python -m pip install -e ".[plots]"
python experiments/plot.py --input results/benchmark.csv --output results/latency.png
```

Check interval semantics, corrections, and historical reads with:

```bash
python -m unittest discover -s tests -v
```

---

## Reference

- [PROV-DM: The PROV Data Model](https://www.w3.org/TR/prov-dm/)
- [ProvSQL Temporal Features](https://provsql.org/docs/user/temporal.html)
- [Provenance Semirings](https://doi.org/10.1145/1265530.1265535)
