# bd — Headless Data Management Kernel PoC in Blood

High-performance, headless data management engine PoC written in [Blood](https://blood-lang.org) (`v0.0.25`), combining Payload CMS-style schema-as-code & rich components with Hybris-style multi-dimensional overlays, batch ingest, optional approvals, hotfix merging, and deterministic future time-travel preview.

## Documentation & Architecture

- **[`docs/CONCEPTS.md`](docs/CONCEPTS.md)** — szczegółowy przewodnik po mechanizmach, opcjach i zasadach działania silnika (z diagramami Mermaid).
- **[`docs/DECISIONS.md`](docs/DECISIONS.md)** — Architecture Decision Records (`ADR-001`..`ADR-007`): dlaczego wybraliśmy dane rozwiązania, jakie były alternatywy i trade-offy.

## Runnable, Tested Examples ([`examples.blood`](examples.blood))

Every concept in `docs/CONCEPTS.md` has a **compiled, test-verified, runnable example** so documentation never drifts from the code:

| Command | Scenario |
| :--- | :--- |
| `blood run -- example 01` | **Layered Overlays & Offer Table** — `global` → `PL` → `PL/pl-PL`, keyed rows (`row:pro.*`), `Val.Tombstone`, `decimal.Decimal`, `FieldOrigin` |
| `blood run -- example 02` | **Workflow, Draft-on-Approved & Hotfix Merge** — `ApprovalPolicy`, `approve`/`revoke`, draft `R3` on frozen `R2`, `merge3` (clean & conflict), `publish_live_cas` |
| `blood run -- example 03` | **Time-Travel Preview & Pins** — future `as_of`, expiration (`effective_until`), exact `pins`, ref graph propagation, RBAC `403` for `Viewer` |
| `blood run -- example 04` | **HTTP API, Materialized Cache & `/v1/mget`** — normalized `refs`, `Cache-Tag`, `X-Materialized-Cache: MISS → HIT`, reverse-dependency invalidation, DataLoader batching |
| `blood run -- example 05` | **Schema-as-Code & 3 Collection Modes** — wildcard row rules, strict typo rejection, typed `Ref` checks, `Versioned` vs `MutableFast` vs `AppendOnly` ledger |
| `blood run -- example 06` | **Pluggable `Storage.Kv` & Crash Recovery** — atomic `WriteBatch` ingest (`ingest_live_batch`), simulated `ENOSPC`, power-loss crash (`SimDisk.crash`) & WAL replay |
| `blood run -- examples` | Runs the complete guided tour (`01` through `06`) |

## Core Layout

- [`model.blood`](model.blood) — revisions, sparse deltas, attestations, `ReadContext`, `LedgerEntry`, `KernelError`, JSON DTOs.
- [`storage.blood`](storage.blood) — `service Storage` effect + `Storage.Memory` (`caps: []`) + crash-safe `Storage.Kv` (`pkg/kv` LSM+WAL, atomic `WriteBatch`, `cas_ref`, reverse-dependency snapshot tags).
- [`engine.blood`](engine.blood) — Git-style commits, approvals/revocations, `publish_live_cas`, `merge3`, layered `resolve_entity`, normalized `resolve_graph`, DataLoader `resolve_mget`, CQRS-lite `resolve_graph_json`.
- [`schema.blood`](schema.blood) — declarative `SchemaRegistry`, wildcard component row specs, typed `Ref` validation, 3 generic `CollectionMode`s.
- [`api_http.blood`](api_http.blood) — `http.App` layer (`GET /health`, `GET /v1/entities/{id}`, `POST /v1/mget`).
- [`verify_model_tests.blood`](verify_model_tests.blood) — exhaustive `pkg/verify` model checking, `verify.spec.conform` against real `engine.blood`, and 4 mutation gates.
- [`quality_tests.blood`](quality_tests.blood) — `merge3` property tests (`std.Tape`, 200 trials), CAS locking, batch ingest, and 8 deterministic `SimFs` disk-fault/power-loss chaos tests.
- [`bench.blood`](bench.blood) — statistical `blood bench` microbenchmarks (`-O3`).

## Quick Start & Quality Gates

Requires [Blood `0.0.25`](https://blood-lang.org) and Clang 16+:

```bash
# Mandatory quality gates (zero warnings, zero drift)
blood check
blood test
blood lint

# Run guided runnable examples
blood run -- examples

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
