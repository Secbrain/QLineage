"""Exact bitemporal lineage and snapshot-bound first-frontier summaries."""
from dataclasses import dataclass, replace
from types import MappingProxyType
from threading import RLock
from collections import deque
from math import ceil, floor, isfinite
import hashlib
import json


def union(*sets):
    out = []
    for lo, hi in sorted(pair for intervals in sets for pair in intervals):
        if not isfinite(lo) or not isfinite(hi) or lo >= hi:
            raise ValueError('valid intervals require finite lo < hi')
        if out and lo <= out[-1][1]:
            out[-1] = (out[-1][0], max(hi, out[-1][1]))
        else:
            out.append((lo, hi))
    return tuple(out)


def intersection(a, b):
    a, b = union(a), union(b)
    out, i, j = [], 0, 0
    while i < len(a) and j < len(b):
        lo, hi = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if lo < hi:
            out.append((lo, hi))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return tuple(out)


def difference(a, b):
    out = []
    for lo, hi in union(a):
        cursor = lo
        for x, y in union(b):
            if y <= cursor or x >= hi:
                continue
            if cursor < x:
                out.append((cursor, x))
            cursor = max(cursor, min(hi, y))
        if cursor < hi:
            out.append((cursor, hi))
    return tuple(out)


@dataclass(frozen=True)
class Assertion:
    id: str
    u: str
    v: str
    valid: tuple
    start: int = 0
    end: int | None = None
    evidence: str = ''

    def __post_init__(self):
        object.__setattr__(self, 'valid', union(self.valid))
        if self.end is not None and self.end <= self.start:
            raise ValueError('empty transaction interval')


@dataclass(frozen=True)
class Generation:
    snapshot: int
    orientation: str
    horizon: tuple
    digest: str
    edges: object
    order: tuple
    summaries: object


def topology(nodes, pairs):
    adj = {v: [] for v in nodes}
    degree = {v: 0 for v in nodes}
    for u, v in sorted(set(pairs)):
        if u not in adj or v not in adj:
            raise ValueError('unknown artifact identifier')
        adj[u].append(v)
        degree[v] += 1
    queue = deque(sorted(v for v in nodes if degree[v] == 0))
    order = []
    while queue:
        u = queue.popleft()
        order.append(u)
        for v in adj[u]:
            degree[v] -= 1
            if degree[v] == 0:
                queue.append(v)
    if len(order) != len(nodes):
        raise ValueError('cycle in history-union graph')
    return tuple(order)


def propagate(root, window, order, edges, summaries=None):
    summaries = summaries or {}
    adj = {u: [] for u in order}
    for (u, v), valid in edges.items():
        adj[u].append((v, valid))
    state, result = {root: union(window)}, {}
    for u in order:
        prefix = state.get(u, ())
        if not prefix:
            continue
        if u in summaries:
            for v, suffix in summaries[u].items():
                result[v] = union(result.get(v, ()), intersection(prefix, suffix))
            continue
        result[u] = union(result.get(u, ()), prefix)
        for v, valid in adj[u]:
            state[v] = union(state.get(v, ()), intersection(prefix, valid))
    return {v: value for v, value in result.items() if value}


class Catalog:
    """In-process MVCC catalog. Immutable generations can be pinned by readers."""
    def __init__(self, nodes, assertions):
        self.nodes = MappingProxyType(dict(nodes))
        self._records = tuple(assertions)
        if len({a.id for a in self._records}) != len(self._records):
            raise ValueError('assertion version IDs must be unique')
        topology(self.nodes, [(a.u, a.v) for a in self._records])
        self.latest = max([0] + [a.start for a in self._records] +
                          [a.end for a in self._records if a.end is not None])
        self._generations, self._current = {}, {}
        self._lock = RLock()

    def _view(self, snapshot, orientation):
        if orientation not in ('impact', 'ancestry'):
            raise ValueError('orientation must be impact or ancestry')
        if not 0 <= snapshot <= self.latest:
            raise ValueError('UNSUPPORTED_HISTORY')
        reverse = orientation == 'ancestry'
        pairs = [(a.v, a.u) if reverse else (a.u, a.v) for a in self._records]
        order = topology(self.nodes, pairs)
        edges, visible = {}, []
        for a in self._records:
            if a.start <= snapshot and (a.end is None or snapshot < a.end):
                pair = (a.v, a.u) if reverse else (a.u, a.v)
                edges[pair] = union(edges.get(pair, ()), a.valid)
                visible.append((a.id, pair, a.valid, a.evidence))
        digest = hashlib.sha256(json.dumps(sorted(visible)).encode()).hexdigest()
        return order, edges, digest

    def correct(self, snapshot, close_ids=(), inserts=()):
        with self._lock:
            if snapshot <= self.latest:
                raise ValueError('corrections require an increasing transaction snapshot')
            close_ids, inserts = set(close_ids), tuple(inserts)
            active = {a.id for a in self._records if a.end is None}
            if not close_ids <= active:
                raise ValueError('only active assertion versions can be closed')
            if any(a.start != snapshot or a.end is not None for a in inserts):
                raise ValueError('replacement must start at correction snapshot')
            staged = tuple(replace(a, end=snapshot) if a.id in close_ids else a
                           for a in self._records) + inserts
            if len({a.id for a in staged}) != len(staged):
                raise ValueError('duplicate assertion version ID')
            topology(self.nodes, [(a.u, a.v) for a in staged])
            self._records, self.latest = staged, snapshot

    def build(self, snapshot, frontiers, horizon, orientation='impact', previous=None):
        with self._lock:
            order, edges, digest = self._view(snapshot, orientation)
        horizon, frontiers = union(horizon), tuple(sorted(set(frontiers)))
        if not set(frontiers) <= self.nodes.keys():
            raise ValueError('unknown frontier')
        summaries = {}
        compatible = (previous is not None and previous.orientation == orientation
                      and previous.horizon == horizon and previous.snapshot <= snapshot)
        changed = set()
        if compatible:
            for pair in set(edges) | set(previous.edges):
                if edges.get(pair, ()) != previous.edges.get(pair, ()):
                    changed.add(pair[1])
            # Closure includes removed historical pairs, not just currently live edges.
            with self._lock:
                pairs = [(a.v, a.u) if orientation == 'ancestry' else (a.u, a.v)
                         for a in self._records]
            children = {v: [] for v in order}
            for u, v in pairs:
                children[u].append(v)
            queue = list(changed)
            for u in queue:
                for v in children[u]:
                    if v not in changed:
                        changed.add(v)
                        queue.append(v)
            incoming = {v: [] for v in order}
            for (u, v), valid in edges.items():
                incoming[v].append((u, valid))
        for f in frontiers:
            if compatible and f in previous.summaries:
                value = dict(previous.summaries[f])
                for v in order:
                    if v in changed:
                        value[v] = union(horizon if v == f else (),
                            *(intersection(value.get(u, ()), valid) for u, valid in incoming[v]))
                value = {v: s for v, s in value.items() if s}
            else:
                value = propagate(f, horizon, order, edges)
            summaries[f] = MappingProxyType(value)
        return Generation(snapshot, orientation, horizon, digest, MappingProxyType(edges),
                          order, MappingProxyType(summaries))

    def publish(self, generation):
        with self._lock:
            if self._view(generation.snapshot, generation.orientation)[2] != generation.digest:
                raise ValueError('generation dependency mismatch')
            key = generation.snapshot, generation.orientation, generation.horizon
            self._generations[key] = generation
            old = self._current.get(generation.orientation)
            if old is None or generation.snapshot > old.snapshot:
                self._current[generation.orientation] = generation

    def pin(self, orientation='impact'):
        with self._lock:
            return self._current.get(orientation)

    def query(self, root, window, snapshot=None, orientation='impact', kind=None,
              generation=None, raw=False):
        window = union(window)
        if root not in self.nodes:
            raise ValueError('unknown root')
        with self._lock:
            if snapshot is None:
                pinned = generation or self._current.get(orientation)
                snapshot = pinned.snapshot if pinned else self.latest
            order, edges, digest = self._view(snapshot, orientation)
            candidates = [generation] if generation else list(self._generations.values())
            match = next((g for g in candidates if g is not None and
                g.snapshot == snapshot and g.orientation == orientation and
                g.digest == digest and not difference(window, g.horizon)), None)
        result = propagate(root, window, order, edges, {} if raw or match is None else match.summaries)
        return {v: s for v, s in result.items() if v != root and (kind is None or self.nodes[v] == kind)}


def select_plans(shards, budget, quantum=1):
    """Rounded multiple-choice knapsack; candidates are (name, bytes, benefit)."""
    if budget < 0 or quantum <= 0:
        raise ValueError('invalid storage budget')
    capacity = floor(budget / quantum)
    dp = [(0.0, ()) for _ in range(capacity + 1)]
    for candidates in shards:
        choices = [('empty', 0, 0)] + list(candidates)
        if any(size < 0 or not isfinite(size) or not isfinite(gain) for _, size, gain in choices):
            raise ValueError('invalid candidate')
        nxt = []
        for z in range(capacity + 1):
            feasible = [(dp[z-ceil(size/quantum)][0]+gain,
                         dp[z-ceil(size/quantum)][1]+(name,))
                        for name, size, gain in choices if ceil(size/quantum) <= z]
            nxt.append(max(feasible, key=lambda x: x[0]))
        dp = nxt
    return dp[capacity]
