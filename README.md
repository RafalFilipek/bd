# bd — Headless Data Management Kernel in Blood

High-performance, headless data management engine written in [Blood](https://blood-lang.org) (`v0.0.25`), unifying:
- **Payload CMS-style Schema-as-Code** & rich components (wildcard Offer Tables, 3 generic collection modes)
- **SAP Hybris-style multi-dimensional overlays** & atomic WAL batch ingest
- **`ReleaseChain` temporal release engine** (forward propagation `K2-1`/`K2-2`, sparse time overlays `K2-3`, surgical post-entry rollback & `Withdrawn` `K2-4`/`K2-5`/`K3-3`, data-driven approval rules + `PreviewToken`, idempotent `CommandRunner`, and zero-parse JSON byte-skeleton stitching)
- **Headless Batch / ImpEx engine** (Excel/TSV tables with default row `*`, cell formulas, inline & subtable price tiers, `Pozycja` ordering + power-user order-independent spreadsheet scripts, Polish Levenshtein diagnostics, and UI-ready `POST /v1/batch/plan` & `POST /v1/batch/apply`).

## Documentation & Architecture

- **[`docs/CONCEPTS.md`](docs/CONCEPTS.md)** — szczegółowy przewodnik po wszystkich mechanizmach, niezmiennikach (`K2-1`..`K3-3`), silniku wsadowym TSV/skrypt i opcjach silnika (z diagramami Mermaid).
- **[`docs/DECISIONS.md`](docs/DECISIONS.md)** — Architecture Decision Records (`ADR-001`..`ADR-012`): dlaczego wybraliśmy dane rozwiązania, alternatywy i trade-offy.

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
| `blood run -- example 07` | **ReleaseChain, ApprovalRules & `PreviewToken`** — `PctChange`/`Changed` rules, `PreviewToken`, `CommandRunner` idempotency, `K2-2` propagation, `resolve_conflict` (`seen_pred`), `K2-3` overlay, `K2-4`/`K3-3` surgical rollback, `K3-1` `next_transition` |
| `blood run -- example 08` | **JSON Byte Skeletons & `GET /v1/rendered/{id}`** — zero-parse byte stitching for Live, future `as_of`, and `null` for withdrawn/missing refs (`K2-5`) |
| `blood run -- example 09` | **Headless Batch / ImpEx (TSV + Power-User Script + HTTP)** — Excel TSV (`*` defaults, formulas, inline tiers, `Pozycja`), power-user script (`$macro`, `+like`, `@other`), `POST /v1/batch/plan` & idempotent `POST /v1/batch/apply` |
| `blood run -- examples` | Runs the complete guided tour (`01` through `09`) |

## Core Layout

- [`model.blood`](model.blood) — revisions, sparse deltas, attestations, `ReadContext`, `LedgerEntry`, `KernelError`, JSON DTOs.
- [`storage.blood`](storage.blood) — `service Storage` effect + `Storage.Memory` (`caps: []`) + crash-safe `Storage.Kv` (`pkg/kv` LSM+WAL, atomic `WriteBatch`, `cas_ref`, `list_ref_keys`, `delete_ref`, reverse-dependency snapshot tags).
- [`engine.blood`](engine.blood) — Git-style commits, approvals/revocations, `publish_live_cas`, `merge3`, layered `resolve_entity`, normalized `resolve_graph`, DataLoader `resolve_mget`, CQRS-lite `resolve_graph_json`.
- [`rules.blood`](rules.blood) — deterministic FNV-1a canonical hashing, `compute_delta`, `PreviewToken` (`pt1:...`), declarative `ApprovalRule` engine (`Changed`, `PctChange`, `AfterEquals`, `All`, `Any`, wildcard paths, `config_hash`).
- [`command.blood`](command.blood) — mandatory-idempotency `CommandRunner` with replay cache, `IdempotencyConflict`, and zero-trace-on-failure (`P1b`).
- [`chain.blood`](chain.blood) — `ReleaseChain` aggregate (`based_on`/`candidate`/`armed_live`, `armed_at`, forward propagation, `K2-1`..`K3-3`, `resolve_conflict`, `add_overlay`, `resolve_armed` + `next_transition`) and 8 declarative `ContentValidator`s.
- [`skeleton.blood`](skeleton.blood) — byte-sliced `JsonSkeleton` materialization & zero-parse/zero-stringify `stitch_skeleton` + `render_entity_stitched`.
- [`batch_model.blood`](batch_model.blood), [`batch_table.blood`](batch_table.blood), [`batch_script.blood`](batch_script.blood), [`batch_engine.blood`](batch_engine.blood) — headless ImpEx/batch engine (TSV + power-user spreadsheet script → unified IR, order-independent dependency solver, cycle/conflict detection, Polish Levenshtein diagnostics, `ApprovalRule`/`SchemaRegistry` checks, atomic idempotent apply).
- [`schema.blood`](schema.blood) — declarative `SchemaRegistry`, wildcard component row specs, typed `Ref` validation, 3 generic `CollectionMode`s.
- [`api_http.blood`](api_http.blood) — `http.App` layer (`GET /health`, `GET /v1/entities/{id}`, `GET /v1/rendered/{id}`, `POST /v1/mget`, `POST /v1/batch/plan`, `POST /v1/batch/apply`).
- [`verify_model_tests.blood`](verify_model_tests.blood) & [`chain_verify_tests.blood`](chain_verify_tests.blood) — exhaustive `pkg/verify` model checking, `verify.spec.conform` against real `engine.blood` and `chain.blood`, and 6 mutation gates.
- [`batch_tests.blood`](batch_tests.blood), [`chain_tests.blood`](chain_tests.blood), [`quality_tests.blood`](quality_tests.blood) — unit/HTTP suites, 500 total `verify.property` PBT trials (`merge3`, `ReleaseChain`, and batch permutation invariance), and 8 `SimFs` crash chaos tests.
- [`bench.blood`](bench.blood) — statistical `blood bench` microbenchmarks (`-O3`).

## Quick Start & Quality Gates

Requires [Blood `0.0.25`](https://blood-lang.org) and Clang 16+:

```bash
# Mandatory quality gates (0 errors, 0 lint findings, 36/36 tests)
blood check
blood test
blood lint

# Run guided runnable examples (01..09)
blood run -- examples

# Run statistical microbenchmarks (-O3)
blood bench

# Run 10,000-record Storage.Kv (LSM+WAL) disk benchmark
blood run --release -- bench-kv /tmp/cms_bench_kv

# Start HTTP/1.1 server backed by persistent Storage.Kv
blood run -- serve 8080 ./cms_data
```

## Measured Benchmarks (`-O3`, Linux x86-64)

| Benchmark | Median | p95 | Peak RSS |
| :--- | ---: | ---: | ---: |
| 30-offer page — **byte-sliced `JsonSkeleton` stitch** | **`364.3 ns`** *(~2.7M pages/s / core, **187× faster**)* | `441.9 ns` | `1.7 MiB` |
| 30-offer page — naive populate + JSON encode | `68.39 µs` | `70.52 µs` | `1.8 MiB` |
| 200-row Offer Table (79 KB JSON) — materialized HIT | **`2.51 µs`** *(~398k req/s / core, **74× faster**)* | `2.67 µs` | `2.1 MiB` |
| 200-row Offer Table (3 scopes + JSON) — on-the-fly | `186.7 µs` | `191.3 µs` | `2.2 MiB` |
| **Headless Batch TSV parse + plan (200 offers, `*` + formulas + tiers)** | **`2.50 ms`** *(~80k offers/s)* | `2.51 ms` | `4.0 MiB` |
| DataLoader `mget` 100 entities | **`107.9 µs`** | `115.1 µs` | `2.1 MiB` |
| `merge3` on 200-row Offer Table | **`63.9 µs`** | `66.8 µs` | `1.7 MiB` |
| `Storage.Kv` batch ingest (10,000 revs, 10×1000 `WriteBatch`) | **`81 ms`** *(~123k rev/s)* | — | — |
