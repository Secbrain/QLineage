# Input and API

## Assertion records

`examples/workflow.json` is a complete input file. `nodes` maps immutable artifact IDs to output types. Every assertion version has:

| Field | Meaning |
| --- | --- |
| `id` | Globally unique assertion-version identifier |
| `u`, `v` | Dependency from input `u` to dependent `v` |
| `valid` | Finite half-open valid-time intervals, e.g. `[[2, 8]]` |
| `start` | Inclusive transaction snapshot; default `0` |
| `end` | Exclusive transaction snapshot; `null` means open |
| `evidence` | Optional evidence-reference string |

Use a single numeric time unit throughout a catalog. Adjacent and overlapping valid intervals are coalesced. A path exists only at instants common to all its edges. The implementation checks acyclicity of the union of all historical dependency pairs.

The root participates in evaluation through its zero-length path, then is omitted from the user answer. Output-type filters apply after traversal. Calibration applicability is not a dependency edge and must not be encoded as expiration of recorded historical dependencies.

## Build, pin, correct, publish

```python
from qlineage import Assertion, Catalog

catalog = Catalog(
    {"input": "source", "run": "execution", "figure": "analysis"},
    [Assertion("a0", "input", "run", ((0, 10),)),
     Assertion("a1", "run", "figure", ((2, 8),))],
)
old = catalog.build(0, ["run"], ((0, 10),))
catalog.publish(old)
reader = catalog.pin()

catalog.correct(1, close_ids=["a1"], inserts=[
    Assertion("a1-v2", "run", "figure", ((2, 4),), start=1),
])
new = catalog.build(1, ["run"], ((0, 10),), previous=old)
catalog.publish(new)

assert catalog.query("input", ((0, 10),), generation=reader)["figure"] == ((2, 8),)
assert catalog.query("input", ((0, 10),), snapshot=1)["figure"] == ((2, 4),)
```

`previous=` enables affected-region recomputation. Each changed edge contributes its head to the affected set; history-union descendants are included. Recalculation uses **all** incoming edges, including those whose tails lie outside the affected set. An empty frontier set is exact traversal.

Snapshots are nonnegative transaction counters. A correction must advance the latest committed counter. Queries can select any counter between zero and the latest commit; they see the versions valid at that counter. An unspecified snapshot uses the newest published generation when available, otherwise the latest committed catalog. Missing, wrong-orientation, or insufficient-horizon materializations trigger exact traversal of the requested snapshot.

Generation objects are immutable within the process. All assertion versions and published generations are retained for the process lifetime. Publication is protected by a process-local lock; a durable manifest store and multiprocess coordination are not implemented. An imported JSON history can reconstruct the catalog after restart.

## Budgeted plan selection

```python
from qlineage import select_plans

benefit, names = select_plans(
    [[("a", 1, 3), ("b", 2, 5)], [("c", 1.6, 4), ("d", 3, 5)]],
    budget=4, quantum=1,
)
assert (benefit, names) == (9.0, ("b", "c"))
```

Each tuple is `(name, summary_bytes, expected_net_benefit)`. An empty plan is inserted for each shard. Bytes are rounded up in units of `quantum`; capacity is rounded down. The optimality claim applies to independent shards and supplied complete plan candidates. This API does not estimate benefits or enforce an allocator's actual resident memory.

## Interval operations

`union`, `intersection`, and `difference` return canonical tuples of disjoint half-open intervals. Snapshot differences can be computed by applying `difference` to corresponding destination interval sets. Multi-root impact is the per-destination union of individual answers. Evidence references are retained in input records; path-witness retrieval is not implemented.
