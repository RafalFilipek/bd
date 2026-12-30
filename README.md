# bd

A generic data engine with an HTTP API, written in [Blood](https://blood-lang.org) `0.0.26`. It keeps data consistent, versioned and planned in time, and gives you the mechanisms to build a system on top: a CMS, a product catalogue, a consent register. It does not know what your data means and has no UI.

**What it does**

- **Schema in code.** Collections, fields, references, unique values and rules about the whole document. A write that breaks them is refused with every error at once.
- **History.** Every change is an immutable revision with who, when and why. Any past moment can be read again.
- **Layers.** One entity for many markets or languages, where each layer holds only what differs.
- **Time.** A change can start and end on a date, alone or in a group with others. Any future moment can be read before it comes, and a write that would break a rule later is refused today, with the reason.
- **Atomic writes.** One entity or a batch of a thousand: all or nothing, safe to repeat, with conflicts detected.
- **Approvals, access and audit.** Rules on fields say who may change what and whose signature a change needs.
- **Feeds.** What changed, what will change, and what is or will be inconsistent.

**What it leaves to you:** pages and addresses, files, spreadsheet import, generated client types, panel texts and layout. The line is simple: the engine holds what cannot be built outside without losing consistency.

## Start

```bash
blood check && blood test && blood lint   # the quality gates
blood run -- examples                     # a tour, in memory
blood run -- serve 8080 ./cms_data        # the API; add --strict behind a login gateway
```

`serve` has no schema, so it refuses writes. Your system is a small Blood program that fills `ApiConfig` (schema, validators, approval rules, access policy) and passes it to `BdApiLive`. [`example_release_group.blood`](example_release_group.blood) is the shortest complete one, and `serve` in [`main.blood`](main.blood) shows the server around it. The running API describes itself in `GET /v1/openapi.json`.

## Docs

- [`docs/CONCEPTS.md`](docs/CONCEPTS.md): how it works (Polish)
- [`docs/DECISIONS.md`](docs/DECISIONS.md): what was chosen, why and at what cost (Polish)
- [`docs/examples/README.md`](docs/examples/README.md): the runnable examples (Polish)

## Code

| Part | Files |
| :--- | :--- |
| Data and schema | [`model`](model.blood), [`schema`](schema.blood), [`schema_export`](schema_export.blood), [`time_rule`](time_rule.blood), [`time_zones`](time_zones.blood), [`patches`](patches.blood), [`projection`](projection.blood) (nested JSON to flat fields and back) |
| Storage | [`storage`](storage.blood) (memory and disk), [`index`](index.blood), [`read_cache`](read_cache.blood) |
| Time | [`engine`](engine.blood), [`temporal`](temporal.blood), [`lifecycle`](lifecycle.blood) (the only place that starts and ends a release), [`consistency`](consistency.blood), [`references`](references.blood) |
| Rules | [`validators`](validators.blood), [`rules`](rules.blood) (approvals), [`access`](access.blood), [`audit`](audit.blood) |
| HTTP | [`writes`](writes.blood) (the only way to write), [`gateway`](gateway.blood), [`api_http`](api_http.blood) (routes), [`api_batch`](api_batch.blood), [`api_releases`](api_releases.blood), [`api_release_groups`](api_release_groups.blood), [`api_withdraw`](api_withdraw.blood), [`api_history`](api_history.blood), [`api_feeds`](api_feeds.blood), [`openapi`](openapi.blood) |

Tests sit next to the code in `*_tests.blood`. [`lifecycle_verify_tests.blood`](lifecycle_verify_tests.blood) and [`presence_verify_tests.blood`](presence_verify_tests.blood) are formal models compared with the real API after every action. `blood bench` runs [`bench.blood`](bench.blood).
