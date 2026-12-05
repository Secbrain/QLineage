# Experiments

## Included protocol

The generator creates a DAG with a forward backbone and local forward branches. Edge validities overlap over a fixed `[0, 100)` horizon. The final quarter of nodes is typed as analysis outputs. Query roots occupy the first quarter and use `[10, 80)` windows. A fixed set of intermediate frontiers provides reusable suffixes.

For each configured size and seed, the benchmark builds a generation, executes exact traversal and first-frontier evaluation over the same roots, and requires equality of the complete canonical answers before emitting timing results. Both paths include snapshot reconstruction and Python metadata processing. Build time is separate; `summary_interval_count` counts interval payloads and is not a byte or RSS measurement.

`frontiers` controls spacing across the full graph; only candidates in the middle half are materialized, so the realized count is approximately half that setting and is recorded in the CSV.

## Outputs

`benchmark.csv` records node count, seed, query count, actual frontier count, build milliseconds, mean query milliseconds for both methods, interval count, and exact-match status. There is no fabricated timing input. `plot.py` aggregates actual CSV rows by graph size and writes a local-result chart.

Python object overhead, repeated snapshot resolution, and small workloads can make materialized evaluation slower than raw traversal. The recorded smoke runs show this regime. Correctness checks require exact answer agreement; timing is reported separately.

## Correctness protocol

The independent oracle starts from raw assertion versions, partitions valid time at assertion and query endpoints, runs Boolean reachability in each cell, and merges adjacent output cells. It does not use the engine's interval recurrence to produce expected answers. Randomized checks vary graph structure, transaction visibility, query windows, frontier sets, roots, and orientations. Separate cases test overlapping-support corrections, inserted reachability, fallback horizons, and late generation publication.

## Scope

Implemented: exact interval algebra, bitemporal snapshot selection, frontier decomposition, affected-region recomputation, immutable process-local generations, and independent-shard budget selection.

The execution backend is an in-process Python catalog. PostgreSQL/ProvSQL integration, compressed persistent blocks, path-witness retrieval, Boolean reachability indexes, retention garbage collection, and crash recovery are not implemented. Benchmark inputs are synthetic DAGs; recorded workflow traces and external baseline engines are not included. Timing values in the CSV are measured by the configured benchmark commands.
