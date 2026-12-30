# bd — Headless Data Management Kernel in Blood

High-performance, headless data management engine written in [Blood](https://blood-lang.org) (`v0.0.26`), unifying:
- **Payload CMS-style Schema-as-Code & Typegen** — global `SchemaRegistry` across CMS, CRM, PIM, Consents (`Enum`, `StringList`, `GroupSchema`, `KeyedMapSchema`, discriminated `BlockGroupSchema`/`BlockSchema`, 3 generic `CollectionMode`s) + `GET /v1/schema?format=json|ts|zod` generating strict TypeScript (`bd-types.ts`), Zod runtime validators (`bd-schemas.ts`), and OpenAPI-ready JSON introspection
- **SAP Hybris-style multi-dimensional overlays** & atomic WAL batch ingest
- **Releases in time** — scheduled releases and campaigns with a start and an end, sparse time overlays, rollback that keeps later edits, data-driven approval rules with a `PreviewToken`, and a formal model checked against the real HTTP API
- **Headless Batch / ImpEx engine** (100% domain-agnostic: Excel/TSV tables with default row `*`, cell formulas, configurable `RangeSeriesSpec` inline & subtable series, `Pozycja` ordering + power-user order-independent spreadsheet scripts, Polish Levenshtein diagnostics, injected `BatchProfile`/`BatchRegistry`, and UI-ready `POST /v1/batch/plan` & `POST /v1/batch/apply`).

## Documentation & Architecture

- **[`docs/SPEC.md`](docs/SPEC.md)** — **kanoniczna specyfikacja produktu i architektury** (kontrakt zagnieżdżonego JSON 1:1 z TS/Zod, rzadki `PATCH` pod dokumenty 600 KB+, jeden model publikacji i czasu, indeksy/`unique`, przenośność `Kv` → `PostgreSQL` + `MongoDB`, RBAC `AccessPolicy`, Media/`BlobStore`, Outbox/Migracje oraz kamienie milowe **M1–M6**).
- **[`docs/tutorials/README.md`](docs/tutorials/README.md)** — **tutoriale wdrożeniowe (jak używać `bd` w swoim projekcie)**:
  - [01. Własny katalog PIM / Logistyka od zera](docs/tutorials/01-own-domain-pim-and-batch.md) (`SchemaRegistry`, `RangeSeriesSpec`, `BatchRegistry`, `BdApi(ApiConfig)`, `curl`)
  - [02. Podpięcie frontendu CMS, CDN `Cache-Tag` i podglądu w przyszłości](docs/tutorials/02-cms-frontend-cache-and-preview.md) (`/v1/rendered`, `/v1/mget`, `as_of`, `pins`, `FieldOrigin`)
  - [03. System zgód RODO + BOK za bramką OIDC](docs/tutorials/03-consent-system-oidc-and-audit.md) (`ApiConfig.strict`, `AppendOnly`, `on_behalf_of`, DSAR `/v1/audit`)
  - [04. Migracje między środowiskami (`DEV → STAGE → PROD`), wydania i Ops](docs/tutorials/04-migrations-releases-and-ops.md) (GitOps `plan`/`apply`, backup `Storage.Kv`)
  - [05. Kompletny CMS od zera + Proste UI w przeglądarce](docs/tutorials/05-build-a-cms-with-ui.md) (Edytor/Admin, strony + unikalny `path`, `BlockGroupSchema` banner/karuzela/oferta z ceną, akceptacja tylko cen, SEO/`robots.txt`, TypeScript/Zod codegen, [`examples/cms-ui/index.html`](examples/cms-ui/index.html))
- **[`docs/examples/README.md`](docs/examples/README.md)** — **punkt wejścia do przykładów**: ścieżki czytania (CMS, Backend, Batch/ImpEx, Security/RODO) oraz osobne przewodniki krok po kroku (`01`..`10`) z diagramami, danymi wejściowymi i wynikami.
- **[`docs/CONCEPTS.md`](docs/CONCEPTS.md)** — szczegółowy przewodnik po wszystkich mechanizmach, kompozytowym Schema-as-Code + TypeScript/Zod codegen, niezmiennikach (`K2-1`..`K3-3`), generycznym silniku wsadowym TSV/skrypt (`RangeSeriesSpec` + `BatchRegistry`), audycie i podwójnej tożsamości (z diagramami Mermaid).
- **[`docs/DECISIONS.md`](docs/DECISIONS.md)** — Architecture Decision Records (`ADR-001`..`ADR-020`): dlaczego wybraliśmy dane rozwiązania, alternatywy i trade-offy.

## Runnable, Tested Examples ([`docs/examples/`](docs/examples/README.md) & [`examples.blood`](examples.blood))

Every concept has both a **human-readable walkthrough guide (`docs/examples/`)** and a **compiled, test-verified runnable scenario** in [`examples.blood`](examples.blood):

| Guide | Command | Scenario |
| :--- | :--- | :--- |
| [01. Warstwy & `FieldOrigin`](docs/examples/01-layered-overlays.md) | `blood run -- example 01` | **Layered Overlays & Offer Table** — `global` → `PL` → `PL/pl-PL`, keyed rows (`row:pro.*`), `Val.Tombstone`, `decimal.Decimal`, `FieldOrigin` |
| [02. Akceptacje & Hotfix](docs/examples/02-approvals-and-hotfixes.md) | `blood run -- example 02` | **Workflow, Draft-on-Approved & Hotfix Merge** — `ApprovalPolicy`, `approve`/`revoke`, draft `R3` on frozen `R2`, `merge3` (clean & conflict), `publish_live_cas` |
| [03. Podgląd w przyszłości](docs/examples/03-time-travel-preview.md) | `blood run -- example 03` | **Time-Travel Preview & Pins** — future `as_of`, expiration (`effective_until`), exact `pins`, ref graph propagation, RBAC `403` for `Viewer` |
| [04. HTTP, Cache & `/v1/mget`](docs/examples/04-http-cache-and-mget.md) | `blood run -- example 04` | **HTTP API, Materialized Cache & `/v1/mget`** — normalized `refs`, `Cache-Tag`, `X-Materialized-Cache: MISS → HIT`, reverse-dependency invalidation, DataLoader batching |
| [05. Schema & 3 tryby](docs/examples/05-schema-and-modes.md) | `blood run -- example 05` | **Schema-as-Code & 3 Collection Modes** — wildcard row rules, strict typo rejection, typed `Ref` checks, `Versioned` vs `MutableFast` vs `AppendOnly` ledger |
| [06. `Storage.Kv` & Crash](docs/examples/06-kv-storage-and-crash.md) | `blood run -- example 06` | **Pluggable `Storage.Kv` & Crash Recovery** — atomic `WriteBatch` ingest (`ingest_live_batch`), simulated `ENOSPC`, power-loss crash (`SimDisk.crash`) & WAL replay |
| [07. Releases & Rules](docs/examples/07-releases-and-rules.md) | `blood run -- example 07` | **Several releases of one offer** — `PctChange`/`Changed` rules, `PreviewToken`, an overlay, an edit that collides with a release (`resolve-conflict`), and calling off a live release without losing later edits |
| [08. JSON Byte Skeletons](docs/examples/08-json-skeletons.md) | `blood run -- example 08` | **JSON Byte Skeletons & `GET /v1/rendered/{id}`** — zero-parse byte stitching & Storage-cached rendering for Live, future `as_of`, and `null` for withdrawn/missing refs (`K2-5`) |
| [09. Batch / ImpEx](docs/examples/09-batch-impex.md) | `blood run -- example 09` | **Headless Batch / ImpEx (TSV + Power-User Script + HTTP + Embedded CLI)** — injected `demo_offer_batch_registry()`, Excel TSV (`*` defaults, formulas, inline `RangeSeries`, `Pozycja`), power-user script (`$macro`, `+like`, `@other`), governed `POST /v1/batch/plan` & atomic idempotent `POST /v1/batch/apply` |
| [10. Audyt & Tożsamość](docs/examples/10-audit-and-identity.md) | `blood run -- example 10` | **Enterprise Audit Trail, Dual Identity & Hash-Chain Verification** — `PrincipalRef` (`actor` + `on_behalf_of`), `BdApi(ApiConfig.strict(...))` (`401`), Day 1 customer self-service grant → Day 2 call-center consultant revocation (`call-rec:...`), `GET /v1/audit?principal_sub=...&verify=true` |
| Example 11 (code) | `blood run -- example 11` | **Declarative RBAC/ABAC `AccessPolicy` & OpenAPI 3.1** — claim-based `AccessRule`, scope globs (`PL`, `PL/*`), field-level `Deny` (`price`), zero-trust `strict_zero_trust`, and live `GET /v1/openapi.json` |
| Example 12 (code) | `blood run -- example 12` | **Media (`FieldType.Media` + `BlobStore` + `/v1/media/*`)** — `BlobStore.LocalFs` + `BlobStore.PresignContract` (S3/GCS), binary PNG upload, typed `MediaRef` validation, and `409 media_in_use` delete guard |
| [13. Cykl życia kampanii](docs/examples/13-campaign-lifecycle.md) | `blood run -- example 13`, in the browser `blood run -- campaign-demo` | **Campaign Lifecycle on Your Own Schema** — a two-collection schema, start and end, `?campaign=` preview before approval, `PATCH` that moves the whole campaign, and revoke while live |
| [Spis i ścieżki czytania](docs/examples/README.md) | `blood run -- examples` | Runs the complete guided tour (`01` through `13`) |

## Core Layout

- [`model.blood`](model.blood) — single source of truth `EntityHead` (per-entity `version` CAS + `next_transition_at`), 32-delta checkpointed `Revision`s, normalized `TimelineEventRecord`/`ReleaseRecord`/`TimeOverlayRecord`/`DraftRecord`, multi-role/claim `CallerIdentity`, `OutboxEvent`, `IdempotencyRecord`, `LedgerEntry`, `KernelError`, and JSON DTOs.
- [`audit.blood`](audit.blood) — generic enterprise audit trail: external identity binding `PrincipalRef` (`idp` + immutable `subject` + point-in-time `display` + `kind`), dual-identity `AuditContext` (`actor` + optional `on_behalf_of`, `auth_context`, `channel`, `correlation_id`, `ticket_ref`, `reason`), cryptographic FIPS 180-4 SHA-256 (`std.crypto.sha256`) per-stream hash-chained `AuditEvent` (`prev_hash -> event_hash`), cursor-paginated `query_audit_page`, and bounded streaming `verify_audit_chain`.
- [`storage.blood`](storage.blood) — portable 21-op `service Storage` effect (designed for `Storage.Kv` today, PostgreSQL & MongoDB Replica Set tomorrow) + O(1)-indexed `Storage.Memory` (`caps: []`) + crash-safe `Storage.Kv` (`pkg/kv` LSM+WAL) with single atomic `Storage.commit(tx)` covering `EntityHead` CAS + revisions + normalized temporal/campaign records + scope-safe `UniqueClaim`, secondary, `revref:` (`used-by`), and `pend:` (approvals inbox) indexes + durable idempotency + transactional `OutboxEvent`s + per-stream SHA-256 `AuditEvent`s.
- [`blob_store.blood`](blob_store.blood) — portable 5-op `service BlobStore` (`put`, `get`, `delete`, `presign_upload`, `presign_download`) with `BlobStore.Memory`, crash-safe atomic `BlobStore.LocalFs` (`std.sys.Fs`, compatible with `Host` and `SimFs`, path-traversal defense `sanitize_blob_key`), and S3/GCS `BlobStore.PresignContract`, plus `sha256_bytes_hex` and MIME allowlist matching.
- [`read_cache.blood`](read_cache.blood) — decoupled `service ReadCache` (`ReadCache.Memory(max_entries)` + `ReadCache.Noop`) with reverse-dependency entity invalidation and `valid_until` TTL bounding (completely separated from `Storage`).
- [`temporal.blood`](temporal.blood) — normalized temporal engine implementing **Wzorzec C (*Scheduled Publisher + Read-Catch-Up*)**: `compute_effective_scope`, live `ApprovalRule` evaluation, `K2-2` forward propagation (`propagate_delta_to_releases`), `GovernanceOptions` (`require_distinct_approver` 4-eyes + `allow_hotfix_bypass`), and multi-entity `CampaignPolicy` (`Atomic` vs `Partial`).
- [`lifecycle.blood`](lifecycle.blood) — the one place that moves a release through `Pending → Armed → Entered → Ended` (or `Expired`): `promote_due_entity` / `promote_due_transitions`, the scheduler tick used by `serve`, the end of a campaign, and rollback. Every step is its own revision, audit event, and commit.
- [`engine.blood`](engine.blood) — unified kernel engine with 32-delta checkpoints (eliminating any lineage depth wall), scope-layer Tombstone preservation (`apply_scope_patch`), audited live/draft publish (`publish_entity_live_audited`, `save_draft_audited`, `ingest_live_batch`), `merge3`, layered `resolve_entity`, normalized `resolve_graph` (resolving `Ref`, `RefList`, `Media`, and `RichText` `ref_link`), DataLoader `resolve_mget`, and `ReadCache`-backed graph rendering.
- [`rules.blood`](rules.blood) — deterministic canonical hashing, `compute_delta`, length-prefixed `PreviewToken` (`pt1:...`) and full-structure `config_hash`, declarative `ApprovalRule` engine (exact `Decimal` cross-multiplication `PctChange`, multi-`*` glob matching, `All`/`Any`).
- [`access.blood`](access.blood) — declarative optional RBAC/ABAC `AccessPolicy` (`Allow`/`Deny` with **Deny-wins**, `PrincipalMatch` over roles/OIDC claims/subjects/`All`/`AnyOf`, `AccessAction`, collection/scope `PL/*`/field `blk:*.price` patterns, zero-trust `strict_zero_trust`, cooperating cleanly with `ApprovalRule`).
- [`validators.blood`](validators.blood) — declarative `ContentValidator`s for rules about a whole document, including `ContentRule` built from generic conditions. [`consistency.blood`](consistency.blood) — checks them at every planned moment, not only at the write. [`patches.blood`](patches.blood) — applying and merging field patches (`merge3_maps`).
- [`batch_model.blood`](batch_model.blood), [`batch_table.blood`](batch_table.blood), [`batch_script.blood`](batch_script.blood), [`batch_engine.blood`](batch_engine.blood) — 100% domain-agnostic headless ImpEx/batch engine (`RangeSeriesSpec`, `BatchProfile`, `BatchRegistry`, `BatchDictionary.register_schema_fields`, TSV + power-user spreadsheet script → unified IR, unified `compute_effective_scope` baseline with zero split-brain against releases, `K2-2` propagation, ranked precedence + `* if` fixpoint solver, UTF-8 Polish Levenshtein diagnostics, exact multi-role `ApprovalRule` checks, atomic `target_campaign_id` campaign staging, and single atomic `Storage.commit` apply with durable idempotency & archived raw source).
- [`schema.blood`](schema.blood) — declarative global `SchemaRegistry` (`DateTime`, `TimeRule`, `RefList`, `RichText` AST, `Media { allowed_mimes, max_bytes }`, `Enum`, `StringList`, `GroupSchema`, `KeyedMapSchema`, PayloadCMS-style discriminated `BlockGroupSchema`/`BlockSchema` with hierarchical `sublists`, optional `UiFieldMeta` labels/descriptions, declarative `indexed: true` / `unique: true` / `unique_per_scope`, `ValidationMode.Strict`/`Draft` with `publish_blockers`, delta-aware `validate_fields_delta_with_mode`, `CollectionSchema.audit` `AuditPolicy`, wildcard specs, typed `Ref`/`Media` validation, 3 generic `CollectionMode`s).
- [`time_rule.blood`](time_rule.blood) & [`time_zones.blood`](time_zones.blood) — `FieldType.TimeRule`: from, until and weekly hours in a time zone. Reads answer `active` and `changes_at` in `time_rules`, and a cached response ends with the next change.
- [`index.blood`](index.blood) — portable secondary index, reverse-ref (`outbound_refs`), & unique constraint model (`EntityIndexUpdate`, `IndexQuery`, `IndexPage`), exact arbitrary-scale order-preserving `Decimal` & typed encoders, typed query filter parser, opaque URL-safe hex cursor codec, and `%XX` query decoder.
- [`projection.blood`](projection.blood) — zero-AST streaming nested JSON hydration (`GET` 1:1 with TypeScript/Zod including `MediaRef`, optional `?meta=origins`) and surgical sparse dehydration (`PUT` + `PATCH` with block & sublist `upsert`/`remove`/`order`, readable collision-free Auto-ID `banner_1`/`slide_1`, and `null` Tombstone for 600 KB+ documents).
- [`typegen.blood`](typegen.blood) — lossless `SchemaIntrospectionDto` JSON export, strict TypeScript generator (`generate_typescript` → `bd-types.ts` with `IsoDateTime`, `RichTextDocument`, `MediaRef`, `BlockPatchOp<T>`, `${Collection}Patch`, `BdCollectionPatches`, block sublists & JSDoc), and Zod runtime validator generator (`generate_zod` → `bd-schemas.ts` with `MediaRefSchema`, `blockPatchOpSchema`, `${Collection}PatchSchema`, `BdPatchSchemas` & `.describe(...)`) directly from `SchemaRegistry`.
- [`openapi.blood`](openapi.blood) — automatic OpenAPI 3.1.0 specification generator (`GET /v1/openapi.json` and `GET /v1/schema?format=openapi`) from declarative `bd_route_specs()` (49 routes) and `SchemaRegistry` (full + sparse `Patch` schemas, `MediaRef`, `UiFieldMeta`, `oneOf` + `discriminator` blocks & sublists).
- [`writes.blood`](writes.blood) — the one way to write over HTTP: `open_write` (identity, access, `X-Idempotency-Key` replay, collection mode, `If-Match`) and `OpenWrite.commit` (content, indexes, audit, outbox event and the stored answer in one `Storage.commit`).
- [`gateway.blood`](gateway.blood) — unified `CommandGateway` & `QueryService` enforcing one contract across all HTTP doors: AuthN (`401`) → `AccessPolicy` RBAC/ABAC (`403 access_denied`) + SHA-256 denial audit, multi-error structured `422` (`errors: [{path, code, message, params}]`), strong `ETag: "v:<n>"` + `If-Match`/`X-Expected-Version` CAS, universal `X-Idempotency-Key` replay & `409` conflict protection, 4-eyes approval guard, and unified 1:1 nested TS/Zod `ReadCache`-backed reads (`GET /entities`, `GET /rendered`, `POST /mget`, `?format=flat` fallback).
- [`api_http.blood`](api_http.blood), [`api_releases.blood`](api_releases.blood), [`api_r3.blood`](api_r3.blood), [`api_campaigns.blood`](api_campaigns.blood), [`api_withdraw.blood`](api_withdraw.blood), [`api_feeds.blood`](api_feeds.blood) & [`api_media.blood`](api_media.blood) — domain-agnostic `http.App` layers **`BdApi(cfg)`** (deterministic with built-in memory `BlobStore`), **`BdApiWithBlobs(cfg)`** (external `BlobStore`), and **`BdApiLive(cfg)`** (live `std.sys.Clock` + `BlobStore.LocalFs`, `ApiConfig.production()`) wired through `CommandGateway`/`QueryService` with nested JSON CRUD/Draft/History/Diff/Restore/Used-By/Inbox/Campaigns/Fast/Ledger/Media/OpenAPI endpoints, cursor-paginated secondary-index collection listing (`GET /v1/collections/{col}/entities`), and normalized temporal workflow.
- [`lifecycle_verify_tests.blood`](lifecycle_verify_tests.blood) — a formal model of the release lifecycle in `pkg/verify`: the rules hold in every reachable state, a model with any rule removed is caught, and the HTTP API answers like the model after every action.
- [`time_rule_tests.blood`](time_rule_tests.blood), [`presence_tests.blood`](presence_tests.blood), [`feeds_tests.blood`](feeds_tests.blood), [`campaign_lifecycle_tests.blood`](campaign_lifecycle_tests.blood), [`m5_media_tests.blood`](m5_media_tests.blood), [`m4_access_openapi_tests.blood`](m4_access_openapi_tests.blood), [`r3_reset_tests.blood`](r3_reset_tests.blood), [`r2_matrix_tests.blood`](r2_matrix_tests.blood), [`r1_reset_tests.blood`](r1_reset_tests.blood), [`audit_tests.blood`](audit_tests.blood), [`batch_tests.blood`](batch_tests.blood), [`rules_tests.blood`](rules_tests.blood), [`cms_tutorial_tests.blood`](cms_tutorial_tests.blood), [`typegen_tests.blood`](typegen_tests.blood), [`projection_tests.blood`](projection_tests.blood), [`releases_http_tests.blood`](releases_http_tests.blood), [`index_tests.blood`](index_tests.blood), [`quality_tests.blood`](quality_tests.blood) — unit/HTTP/security/audit/multi-domain/typegen/M1-projection/M2-releases/M3-indexes/R1-reset/R2-CI-matrix/R3-campaigns-richtext/M4-rbac-abac-openapi/M5-media-blobstore/600 KB-stress/CMS-tutorial regression suites, 500 `verify.property` PBT trials (`merge3`, random release stories, and batch permutation invariance), and `SimFs` power-loss/ENOSPC/atomic `Storage.commit`/LocalFs-blob-durability/Kv-index-durability/disk-tamper-detection chaos tests.
- [`bench.blood`](bench.blood) — 11 statistical `blood bench` microbenchmarks (`-O3`).

## Quick Start & Quality Gates

Requires [Blood `0.0.26`](https://blood-lang.org) and Clang 16+:

```bash
# Mandatory quality gates (0 errors, 0 lint findings, 100/100 tests)
blood check
blood test
blood lint

# Run guided runnable examples (01..13)
blood run -- examples

# Promote due scheduled transitions once (`serve` does this every second by itself)
blood run -- promote-due ./cms_data

# Run statistical microbenchmarks (-O3, Storage.Memory)
blood bench --samples 7 --warmup-ms 100 --min-ms 150

# Run 10,000-record Storage.Kv (LSM+WAL on disk) benchmark
blood run --release -- bench-kv /tmp/cms_bench_kv

# Start HTTP/1.1 server backed by persistent Storage.Kv & live Clock (pass --seed-demo / --strict)
blood run -- serve 8080 ./cms_data
```

## Measured Benchmarks (`-O3`, Linux x86-64)

### In-Memory Kernel (`blood bench`, `Storage.Memory`)

| Benchmark | Median | p95 | Peak RSS |
| :--- | ---: | ---: | ---: |
| 30-offer page — **`render_entity_stitched` (`Storage` `LiveSnapshot` HIT)** | **`472.9 ns`** *(~2.1M pages/s / core, **138× faster**)* | `484.5 ns` | `1.8 MiB` |
| 30-offer page — naive populate + JSON encode | `65.27 µs` | `66.01 µs` | `2.0 MiB` |
| 200-row Offer Table (79 KB JSON) — materialized HIT | **`2.27 µs`** *(~440k req/s / core, **82× faster**)* | `2.44 µs` | `2.3 MiB` |
| 200-row Offer Table (3 scopes + JSON) — on-the-fly | `186.9 µs` | `189.9 µs` | `2.4 MiB` |
| **600 KB page (120 blocks) — surgical 66 B `PATCH` (1-key delta + validation + ack)** | **`53.2 µs`** *(**35× faster** than full `PUT`, **9,000× less upload**)* | `1.01 ms` | `7.3 MiB` |
| 600 KB page (120 blocks) — full 600 KB `PUT` | `1.87 ms` | `1.89 ms` | `9.2 MiB` |
| **Batch TSV plan — 1 row in 1,000-offer catalog (O(1) lazy load)** | **`11.10 µs`** *(~90k plans/s / core)* | `11.28 µs` | `3.7 MiB` |
| **Batch TSV plan — 200 offers governed (`Schema` + `Validators` + `ApprovalRules`)** | **`2.80 ms`** *(~71k offers/s)* | `3.22 ms` | `5.6 MiB` |
| DataLoader `mget` 100 entities | **`99.15 µs`** | `105.5 µs` | `2.2 MiB` |
| `merge3` on 200-row Offer Table | **`77.36 µs`** | `120.7 µs` | `2.0 MiB` |

### Persistent Disk Engine (`blood run --release -- bench-kv`, `Storage.Kv` LSM+WAL)

| Benchmark | Measured Result |
| :--- | :--- |
| Atomic batch ingest (`10,000` revs, `10×1000` `WriteBatch` via `commit_batch`) | **`97 ms`** *(~**102k rev/s**, 240,623 allocs)* |
| Cold point reads (`1,000` entities from LSM+WAL) | **`3.49 ms`** *(**~3 µs/read**)* |
| 200-row Offer Table (`79,053 B` JSON) on-the-fly vs raw-framed materialized HIT | **`257` allocs → `8` allocs** *(**32× fewer allocs**, zero double JSON parse)* |
