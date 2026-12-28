# bd — Headless Data Management Kernel PoC in Blood

High-performance, headless data management engine PoC written in [Blood](https://blood-lang.org) (`v0.0.25`), combining Payload CMS-style schema-as-code & rich components with Hybris-style multi-dimensional overlays, batch ingest, optional approvals, hotfix merging, and deterministic future time-travel preview.

## Core Architecture

- **Pure Effect-Based Kernel (`caps: []`)** — [model.blood](model.blood), [engine.blood](engine.blood), [schema.blood](schema.blood)
  - Immutable Git-style revisions (`Revision`) with sparse field/row deltas (`row:pro.price`, `row:pro.product`, `Val.Tombstone`, 96-bit `decimal.Decimal` money values).
  - Append-only attestations (`Approve` / `Revoke`) bound strictly to immutable `rev_id`s (supports optional `required = 0` or strict multi-reviewer policies, drafts branched on frozen approved-pending revisions, and fast-track hotfixes).
  - Field/row-level 3-way merge (`merge3`) and optimistic Compare-And-Swap (`publish_live_cas` / `Storage.cas_ref`).
  - Explicit `ReadContext` (`as_of`, `scope_chain`, `overlays`, `pins`, `actor_role`) enabling deterministic future time-travel & per-entity version preview propagated across normalized references.
  - CQRS-lite **Materialized Live Read** (`resolve_graph_json`) with automatic reverse-dependency invalidation on publish/hotfix.
- **Schema-as-Code & 3 Generic Collection Modes** — [schema.blood](schema.blood)
  - Declarative `SchemaRegistry` with wildcard component row patterns (`row:*.price`, `row:*.product`), strict field checks, and typed `Ref` target validation.
  - `Versioned` (Git-style revisions, overlays, approvals, merge, time-travel), `MutableFast` (O(1) direct writes for hot data), and `AppendOnly` (immutable monotonic ledger with optional `content_rev_ref` to versioned text).
- **Pluggable `Storage` Effect** — [storage.blood](storage.blood)
  - `Storage.Memory` — zero-capability in-memory adapter.
  - `Storage.Kv` — crash-safe embedded LSM + WAL + Blob persistence via `pkg/kv` with atomic `WriteBatch` commits and batch ingest (`ingest_live_batch`).
- **Cache-Aware HTTP API (`pkg/http`)** — [api_http.blood](api_http.blood)
  - `GET /health`
  - `GET /v1/entities/{id}?scope=...&include=...&now=...&as_of=...&overlay=...&pin=...` — normalized `refs` (no `depth` duplication), automatic `Cache-Tag` & `Cache-Control` headers, `X-Materialized-Cache: HIT|MISS`, and RBAC `X-Role` preview enforcement.
  - `POST /v1/mget` — DataLoader-friendly batch fetch with deduplication and shared `ReadContext`.

## Verification & Quality

- **Formal Model Checking + Conformance (`pkg/verify`)** — [verify_model_tests.blood](verify_model_tests.blood): exhaustive state-space proofs for strict (`required=2`) and open (`required=0`) workflows, 4 fail-first mutation gates, and `verify.spec.conform` driving the real production `engine.blood` across every reachable edge.
- **Property-Based & Chaos Testing** — [quality_tests.blood](quality_tests.blood): 200-trial `std.Tape` property tests on `merge3` algebraic laws + 8 deterministic `SimDisk`/`SimFs` disk-fault (`EIO`/`ENOSPC`) & power-loss crash recovery tests on `Storage.Kv`.

## Quick Start

Requires [Blood `0.0.25`](https://blood-lang.org) and Clang 16+:

```bash
blood check
blood test
blood lint

# Run interactive Offer Table + HTTP API + 3-mode demo
blood run

# Run statistical microbenchmarks (-O3)
blood bench

# Run 10,000-record Storage.Kv (LSM+WAL) disk benchmark
blood run --release -- bench-kv /tmp/cms_bench_kv

# Start HTTP/1.1 server backed by persistent Storage.Kv
blood run -- serve 8080 ./cms_data
```

## Measured Benchmarks (`-O3`, Linux x86-64)

| Benchmark | Median | Peak RSS |
| :--- | ---: | ---: |
| 200-row Offer Table (3 scopes + JSON) — on-the-fly | `175.0 µs` | `1.9 MiB` |
| 200-row Offer Table (79 KB JSON) — materialized HIT | **`2.11 µs`** *(~473k req/s / core)* | `1.8 MiB` |
| DataLoader `mget` 100 entities | **`95.2 µs`** | `1.8 MiB` |
| `merge3` on 200-row Offer Table | **`45.7 µs`** | `1.4 MiB` |
| `Storage.Kv` batch ingest (10,000 revs, 10×1000 `WriteBatch`) | **`81 ms`** *(~123k rev/s)* | — |
