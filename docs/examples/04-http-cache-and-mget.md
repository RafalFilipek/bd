# 04. HTTP API, znormalizowane referencje, materializowany cache i DataLoader (`/v1/mget`)

> **Uruchom:** `blood run -- example 04` *(lub `blood run -- example http`)*  
> **Kod:** [`example_04_http_refs_mget_and_cache`](../../examples.blood#L198-L250)

---

## Problem z życia

W klasycznych headless CMS-ach (np. Payload z `depth=5`) głębokie zagnieżdżanie JSON-a prowadzi do:
- eksplozji rozmiaru payloadu (ten sam produkt wklejony 20 razy w jednej odpowiedzi),
- problemów z cyklami i nieprzewidywalnego czasu zapytania,
- niemożności precyzyjnego czyszczenia cache, gdy zmieni się jeden z produktów użytych na 100 stronach.

`bd` świadomie **rezygnuje z nieograniczonego `depth`** na rzecz dwóch szybkich wzorców:
1. **`GET /v1/entities/{id}?include=...`** — zwraca znormalizowany wynik (`data` + płaska mapa `refs` bez duplikatów) z automatycznymi `Cache-Tag` i materializowanym snapshotem Live.
2. **`POST /v1/mget`** — DataLoader batching: pobiera wiele encji po ID w jednym zapytaniu, deduplikuje powtórzenia i osobno zwraca listę `missing`.

---

## Co dzieje się krok po kroku

```mermaid
sequenceDiagram
    participant C as Klient HTTP
    participant API as CmsApi + Storage
    C->>API: 1. GET /v1/entities/offer:table?include=row:pro.product
    API-->>C: 200 OK | X-Materialized-Cache: MISS | Cache-Tag: entity:offer:table,entity:prod:fiber
    C->>API: 2. GET /v1/entities/offer:table?include=row:pro.product
    API-->>C: 200 OK | X-Materialized-Cache: HIT | Cache-Control: public, max-age=60...
    Note over API: Hotfix na prod:fiber (cena -> 84.99)<br/>automatycznie inwaliduje snapshot offer:table!
    C->>API: 3. GET /v1/entities/offer:table?include=row:pro.product
    API-->>C: 200 OK | X-Materialized-Cache: MISS (swieza cena 84.99)
    C->>API: 4. POST /v1/mget { ids: [prod:fiber, prod:fiber, offer:table, missing:1] }
    API-->>C: 200 OK | zdeduplikowane entities + missing: ["missing:1"]
```

1. **Pierwszy `GET /v1/entities/offer:table?...&include=row:pro.product`:**
   - Zwraca `X-Materialized-Cache: MISS` i zapisuje gotowy zserializowany snapshot wraz z odwrotnym indeksem zależności (`offer:table` zależy od `prod:fiber`).
   - Emituje nagłówek `Cache-Tag: entity:offer:table,entity:prod:fiber` gotowy pod Fastly / Cloudflare / Varnish.
2. **Drugi identyczny `GET`:**
   - Zwraca **`X-Materialized-Cache: HIT`** prosto ze snapshotu (w benchmarkach `-O3`: **`2.27 µs`** dla 200-wierszowej tabeli 79 KB JSON!).
3. **Hotfix na referencjonowanym produkcie `prod:fiber` (`price = 84.99`):**
   - Ponieważ `Storage` zna odwrotną zależność `prod:fiber → offer:table`, publikacja hotfixa **automatycznie czyści snapshot `offer:table`**.
   - Trzeci `GET` daje znowu `MISS` i od razu zwraca aktualną cenę `84.99`.
4. **Batch `POST /v1/mget`:**
   - Klient wysyła `["prod:fiber", "prod:fiber", "offer:table", "missing:1"]`.
   - Serwer deduplikuje powtórzone `prod:fiber` (zwraca go raz), zwraca `offer:table` i raportuje `"missing": ["missing:1"]`.

---

## Rzeczywisty wynik uruchomienia

```text
=== Example 04: HTTP Normalized Refs, Materialized Cache & /v1/mget ===
1st GET status=200 X-Materialized-Cache=MISS Cache-Tag=entity:offer:table,entity:prod:fiber
2nd GET status=200 X-Materialized-Cache=HIT Cache-Control=public, max-age=60, stale-while-revalidate=300
After hotfix on prod:fiber -> 3rd GET X-Materialized-Cache=MISS
POST /v1/mget status=200 Cache-Tag=entity:prod:fiber,entity:offer:table
POST /v1/mget body: {"entities":[{"entity_id":"prod:fiber", ... "price":"84.99" ...}, ...],"missing":["missing:1"], ...}
```

---

## Co ten przykład udowadnia

1. **CQRS-lite bez zewnętrznego Redisa:** materializowane snapshoty Live działają wbudowanie i są atomowo czyszczone przez odwrotne zależności.
2. **Zero problemu N+1 po stronie frontendu/BFF:** `include` i `/v1/mget` eliminują kaskadowe odpytywanie po pojedynczych ID.
3. **Dynamiczne `Cache-Control`:** TTL na Live jest automatycznie przycinany do najbliższej zaplanowanej zmiany (np. jeśli promocja wchodzi za 40 sekund, `max-age` nigdy nie przekroczy 40s).

---

## Gdzie szukać w kodzie

- Scenariusz: [`example_04_http_refs_mget_and_cache`](../../examples.blood#L198-L250)
- `resolve_graph`, `resolve_graph_json`, `resolve_mget`: [`engine.blood`](../../engine.blood)
- Endpointy `GET /v1/entities/{id}` i `POST /v1/mget`: [`api_http.blood`](../../api_http.blood)

---

[← Poprzedni: 03. Podgląd w przyszłości](03-time-travel-preview.md) | [Spis przykładów](README.md) | [Następny: 05. Schema-as-Code i 3 tryby kolekcji →](05-schema-and-modes.md)
