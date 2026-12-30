# `bd` — Specyfikacja Produktowa i Architektoniczna (`SPEC.md`)

> **Status:** Kanoniczny kontrakt produktu po refinemenencie (2026-12-29).  
> Ten dokument jest **jedynym źródłem prawdy** dla architektury, kontraktu HTTP/JSON, przenośności baz danych (`Storage.Kv` → `PostgreSQL` + `MongoDB`) oraz kolejności realizacji kamieni milowych **M1–M6**.

---

## 1. Wizja i granice odpowiedzialności

`bd` to w 100% **headless, wysoko wydajny silnik zarządzania danymi** (CMS, PIM, CRM, zarządzanie zgodami RODO, konfiguracja, katalogi ofertowe) napisany w [Blood](https://blood-lang.org):
- **Zero logiki domenowej w rdzeniu:** silnik nie zna pojęć „oferta”, „zgoda”, „produkt” ani „strona”. Każda domena jest opisana deklaratywnie w **Schema-as-Code** (`SchemaRegistry`).
- **Jedno źródło prawdy (Single Source of Truth):** z jednego `SchemaRegistry` wynikają automatycznie:
  1. Walidacja zapisu (typy, grupy, mapy, dyskryminowane bloki, cross-field `conditions`),
  2. Indeksy wtórne i ograniczenia `unique: true`,
  3. Kontrakt HTTP API + **OpenAPI 3.1** (`GET /v1/openapi.json`),
  4. Typy **TypeScript** (`GET /v1/schema?format=ts`),
  5. Walidatory **Zod** (`GET /v1/schema?format=zod`),
  6. Kolumny silnika wsadowego **Batch / ImpEx** (`BatchDictionary.register_schema_fields`).
- **Praca na dużych dokumentach (600 KB+, setki komponentów):** na zewnątrz czysty zagnieżdżony JSON 1:1 z TypeScript/Zod; w środku rzadkie klucze, `merge3` na poziomie komórki/pola, przesyłanie wyłącznie delty (`PATCH`) i pełna walidacja cross-field po stronie serwera.

---

## 2. Kontrakt JSON, duże dokumenty (600 KB+) i semantyka zapisu

### 2.1. Odczyt (`GET`) — czysty zagnieżdżony JSON 1:1 z TypeScript/Zod
Każdy endpoint odczytu (`GET /v1/entities/{id}`, `GET /v1/rendered/{id}`, `POST /v1/mget`, `GET /v1/collections/{col}/entities`) zwraca **zagnieżdżony obiekt `data` pasujący 1:1 do wygenerowanych typów TS/Zod** — klient nigdy nie musi ręcznie parsować `comp:hero.title` ani `components_order`.

```json
{
  "entity_id": "page:fiber",
  "collection": "page",
  "scope_chain": ["global", "PL"],
  "data": {
    "title": "Internet Światłowodowy",
    "path": "/oferty/swiatlowod",
    "seo": { "title": "Światłowód 1 Gb/s", "noindex": false },
    "layout": [
      { "id": "hero", "type": "banner", "title": "1 Gb/s do domu", "cta": "Sprawdź" },
      { "id": "slides", "type": "carousel", "items": ["Bez limitu", "Wi-Fi 7"] },
      { "id": "offer_pro", "type": "offer", "name": "Pakiet Pro", "price": "99.99" }
    ]
  },
  "active_revs": [12, 19],
  "cache_tags": ["entity:page:fiber"],
  "cacheable": true
}
```

- **Metadane pochodzenia (`FieldOrigin`) nie brudzą `data`:** opcjonalny parametr `?meta=origins` dołącza obok `data` osobny obiekt `"origins": { "title": { "scope": "PL", "source": "live", "rev_id": 19 }, ... }`.
- **Mapowanie wewnętrzne (przezroczyste dla klienta):** warstwa projekcji (`projection.blood`) mapuje w obie strony między strukturą JSON a płaską mapą `Map<str, Val>` (dzięki czemu pod spodem nadal bezstratnie działają rzadkie nakładki `global -> PL -> PL/pl-PL`, `Val.Tombstone`, bezkonfliktowy `merge3` i wildcardy `ApprovalRule` typu `comp:*.price`).

### 2.2. Zapis dużych dokumentów: `PATCH` (rzadka delta) vs `PUT` (pełny dokument)
Edytor zmieniający tytuł 1 banera na stronie o wadze **600 KB** nie może wysyłać ani zapisywać kopii całego dokumentu:

- **`PATCH /v1/entities/{id}?scope=PL`** — **domyślna ścieżka edycji** (wysyłasz tylko zmianę, np. 300 B):
  - Pola skalarne i `GroupSchema`: podajesz tylko zmienione pola (`"seo": { "title": "Nowe SEO" }`); jawny **`null`** na polu opcjonalnym zapisuje `Val.Tombstone` (usuwa nadpisanie w danym scope).
  - **`BlockGroupSchema` (np. `layout`)** obsługuje operacje strukturalne bez wysyłania nietkniętych bloków:
    ```json
    {
      "layout": {
        "upsert": [{ "id": "hero", "title": "Nowy nagłówek" }],
        "remove": ["old_banner"],
        "order": ["hero", "slides", "offer_pro"]
      }
    }
    ```
  - **`KeyedMapSchema` (np. `tiers`)**: `"tiers": { "b2b": { "price": "249.00" }, "old_tier": null }`.
  - **Walidacja cross-field po stronie serwera:** serwer w RAM-ie nakłada małą deltę na aktualny zmaterializowany stan encji (wraz z dziedziczeniem scope'ów) i uruchamia **pełną walidację na stanie wynikowym** (wszystkie `FieldSpec`, `BlockGroupSchema`, cross-field `ContentValidator` oraz reguły warunkowe `conditions` w stylu PayloadCMS — np. `RequiredIf`, `Rule`). Do `Storage` zapisywana jest **wyłącznie mała delta** (np. 300 B), nie kopia 600 KB!
- **`PUT /v1/entities/{id}?scope=PL`** — pełne zastąpienie stanu encji w danym scope kompletnym obiektem zgodnym 1:1 z TS/Zod (wygodne dla małych encji, importów i klientów REST).

### 2.3. Walidacja: `draft` (szkic) vs `strict` (publikacja)
Aby edytor mógł bezpiecznie zapisać rozgrzebany szkic strony, ale nigdy nie zepsuł typów ani produkcji:
1. **Zawsze twardo walidowane (`422` nawet na szkicu):** poprawność typów (`Text`/`Int`/`Money`/`Bool`/`Enum`/`StringList`/`Ref`/`Media`), brak literówek (`strict_fields`), znany `block_type`, brak obcych pól między blokami i spójność `order`.
2. **Kompletność i warunki biznesowe (`required`, cross-field `conditions`):**
   - Przy zapisie szkicu (`mode=draft`): zapis **przechodzi (`200/201`)**, a odpowiedź zwraca listę **`publish_blockers`** (np. `[{ "field": "layout.offer_pro.price", "reason": "required before publish" }]`), żeby UI mogło od razu podświetlić braki.
   - Przy publikacji (`publish` / `schedule` / `mode=strict`): dowolny `publish_blocker` **twardo blokuje operację kodem `422`**.

---

## 3. Jeden spójny model publikacji i czasu

Publikacja i czas mają jeden model ([`lifecycle.blood`](../lifecycle.blood), [`temporal.blood`](../temporal.blood)):
- **Jedna prawda dla wszystkich encji `Versioned`:** każda publikacja (natychmiastowa lub przyszła), czasowa nakładka (`TimeOverlay`), hotfix, cofnięcie (`revoke`), rollback i wycofanie (`Withdrawn`) działają na tej samej encji i jej wydaniach.
- **Jeden punkt odczytu:** `GET /v1/entities/{id}?scope=...&as_of=...` oraz `GET /v1/rendered/{id}?scope=...&as_of=...` natywnie rozwiązują zarówno stan Live, jak i przyszły/przeszły stan na `as_of`, propagując ten sam `ReadContext` po grafie relacji i wyliczając `next_transition` dla nagłówka `Cache-Control: max-age`.
- **Jedno spójne workflow po HTTP:**
  - `POST /v1/entities/{id}/drafts` (utworzenie/aktualizacja szkicu — także na bazie już zaakceptowanej wersji oczekującej),
  - `POST /v1/entities/{id}/releases` (zaplanowanie publikacji na `effective_at` lub natychmiast),
  - `GET /v1/entities/{id}/releases/{rid}/preview` (diff + `PreviewToken` + `required_roles` + `publish_blockers`),
  - `POST /v1/entities/{id}/releases/{rid}/approve` / `revoke` / `resolve-conflict`,
  - `POST /v1/entities/{id}/hotfix` (szybka poprawka na Live z propagacją `K2-2`),
  - `POST /v1/entities/{id}/overlays` (rzadka nakładka czasowa `K2-3`, np. weekend promo).

---

## 4. Indeksy wtórne, `unique: true` i zapytania listujące

- **Deklarowane w `SchemaRegistry`** (zero ad-hoc skanów pełnych kolekcji w produkcji):
  - `unique: true` na `FieldSpec` (opcjonalnie z `unique_per_scope: true|false`) — np. `path` w kolekcji `page` lub `sku` w `product`. Wymuszane atomowo w tej samej transakcji zapisu (`409 Conflict` przy duplikacie) — znika potrzeba ręcznych encji pomocniczych typu `route:*`!
  - `indexed: true` na `FieldSpec` — dla pól używanych w filtrowaniu/sortowaniu (np. `currency`, `stage`, `status`, `updated_at`, `path`).
- **Endpoint listujący:**
  - `GET /v1/collections/{col}/entities?scope=PL&filter[stage]=qualified&sort=updated_at:desc&limit=50&cursor=...`
  - Obsługuje wyłącznie zindeksowane pola (`400` przy próbie filtrowania po niezindeksowanym polu — przewidywalna wydajność `O(log N + K)`), paginację kursorową i zwraca zagnieżdżony JSON 1:1 z TS/Zod.
- **Full-text search poza rdzeniem:** wyszukiwanie pełnotekstowe (Elasticsearch / OpenSearch / Meilisearch) podpinane jest przez transakcyjny **Outbox** (sekcja 8), nie w rdzeniu bazy.

---

## 5. Przenośność `Storage` (Kv → PostgreSQL + MongoDB) i prawdziwy `Clock`

Ponieważ docelowo silnik będzie wspierał zarówno **PostgreSQL**, jak i **MongoDB (Replica Set)**, od razu zamrażamy twarde reguły kontraktu `service Storage`:

| Reguła projektowa | `Storage.Kv` (embedded) | PostgreSQL | MongoDB (Replica Set) |
| :--- | :--- | :--- | :--- |
| **Brak JOIN-ów w `Storage`** | Point lookup + batch `mget` | Point lookup + `WHERE id = ANY($1)` | Point lookup + `$in` |
| **Atomowy batch z limitem rozmiaru** | `kv.WriteBatch` (limit max `N` encji/operacji) | `BEGIN ... COMMIT` (spójny limit) | Multi-doc transaction (limit <16 MB / max ops na tx) |
| **Optymistyczny CAS** | Sprawdzenie w mutexie + `WriteBatch` | `UPDATE ... WHERE version = $1` | `findOneAndUpdate({ _id, version })` |
| **Indeksy i `unique`** | Klucze `uniq\|...` i `idx\|...` w tym samym `WriteBatch` | Indeksy `UNIQUE` / `BTREE` | Compound `unique` / B-tree indexes |
| **Zegar (`service Clock`)** | `Clock.System` w `serve`, `Clock.Fixed(t)` w testach | `Clock.System` / UTC epoch | `Clock.System` / UTC epoch |
| **Audyt + Outbox** | Zapisane w tym samym `WriteBatch` | Zapisane w tej samej transakcji SQL | Zapisane w tej samej sesji transakcyjnej |

**Zasada twarda:** żadna operacja rdzenia nie może polegać na możliwościach specyficznych wyłącznie dla LSM/Kv (np. dowolnych skanach prefiksów poza jawnymi metodami indeksu w `service Storage`), a w trybie serwera HTTP znika zahardkodowany `server_now: 1500` na rzecz efektu `Clock`.

---

## 6. Opcjonalny RBAC / ABAC (`AccessPolicy`)

Uprawnienia pozostają **opcjonalne** (domyślnie w dev wyłączone/proste) i **całkowicie odpięte od konkretnych domen**:
- Konfiguracja deklaratywna `AccessPolicy`:
  ```blood
  AccessRule {
      id: "pl_editors_pages",
      effect: AccessEffect.Allow, // lub Deny (Deny zawsze wygrywa)
      principals: PrincipalMatch.Role("editor"), // lub Claim("dept", "marketing")
      actions: [Action.Read, Action.WriteDraft, Action.Publish],
      collections: ["page"],
      scope_patterns: ["PL", "PL/*"],
      field_patterns: ["*"], // lub np. Deny dla ["comp:*.price", "site_settings.*"]
  }
  ```
- **Współpraca z `ApprovalRule`:** `AccessPolicy` decyduje *czy w ogóle wolno wykonać akcję* (`403 Forbidden` + zdarzenie `outcome: "denied"` w audycie); `ApprovalRule` decyduje *czyje podpisy są potrzebne do publikacji* (`409 Conflict` / kolejka akceptacji).
- Odczyt audytu (`GET /v1/audit*`) i podgląd nieopublikowanych stanów (`as_of != now`, `draft`, `pins`) wymagają jawnych uprawnień (`Action.ReadAudit`, `Action.Preview`).

---

## 7. Media i pliki binarne (`FieldType.Media` + `service BlobStore`)

- Nowy typ w schemacie: **`FieldType.Media { allowed_mimes: Vec<str>, max_bytes: u64 }`** (w TS/Zod emitowany jako typowany obiekt/referencja mediów z `media_id`, `url`, `mime`, `width`, `height`, `alt`).
- Metadane mediów żyją w standardowej kolekcji (`media:*`: `sha256`, `mime`, `bytes`, `width`, `height`, `storage_key`, opcjonalne `alt` w warstwach językowych!).
- Bajty plików obsługuje wąski, wymienny efekt **`service BlobStore`**:
  - `BlobStore.Memory` (testy),
  - `BlobStore.LocalFs(dir)` (dev / single-node),
  - Kontrakt pod S3/GCS (`put`, `get`, `delete`, `presign_upload`, `presign_download`).
- Przetwarzanie obrazków (resize/WebP/AVIF) świadomie zostawiamy dedykowanej warstwie CDN / imgproxy przed `BlobStore` — rdzeń `bd` pozostaje lekki i szybki.

---

## 8. Transakcyjny Outbox i Migracje między środowiskami

### 8.1. Transakcyjny Outbox
Każda zaakceptowana mutacja (`publish`, `fast.put`, `ledger.append`, `delete`, `media.upload`) atomowo dopisuje zdarzenie do kolejki **`OutboxEvent`** w tej samej transakcji `Storage`:
- Pola: `seq`, `event_type` (`entity.published`, `entity.withdrawn`, `fast.updated`, `ledger.appended`), `collection`, `entity_id`, `scope_key`, `rev_id`, `cache_tags`, `occurred_at`.
- Konsumenci (CDN purge, Meilisearch/OpenSearch indexer, CRM webhooki) czytają przez `GET /v1/outbox?after_seq=...&limit=...` lub podpięty worker — **gwarancja *at-least-once* bez utraty zdarzeń po crashu**.

### 8.2. Deterministyczne Migracje (`DEV → STAGE → PROD`)
- **Paczka migracyjna (`ChangeBundle`):** deterministyczny, wersjonowany plik JSON/TSV zawierający:
  - `schema_fingerprint` (wykrywa niezgodność wersji schematu między `STAGE` a `PROD` zanim cokolwiek zapisze!),
  - listę encji i zakresów (`scope_key`, `data`/`patch`, wymagane `deps`),
  - `bundle_hash` + obowiązkowy `X-Idempotency-Key`.
- **Przepływ 3-krokowy:** `export` (wybrane encje/kolekcje/scope'y) → `plan` (dry-run diff na środowisku docelowym + walidacja schematu + wykrycie konfliktów z hotfixami na PROD) → `apply` (atomowy zapis z pełnym śladem audytowym).

---

## 9. Kompletny katalog HTTP API + OpenAPI 3.1

Docelowa powierzchnia `BdApi(cfg: ApiConfig)` (każdy endpoint udokumentowany automatycznie w `GET /v1/openapi.json`):

| Grupa | Endpointy |
| :--- | :--- |
| **System & Kontrakty** | `GET /health`, `GET /v1/schema?format=json\|ts\|zod\|openapi`, `GET /v1/openapi.json` |
| **Odczyt encji & Listy** | `GET /v1/entities/{id}`, `GET /v1/rendered/{id}`, `POST /v1/mget`, `GET /v1/collections/{col}/entities`, `GET /v1/entities/{id}/used-by` |
| **Zapis & Workflow (`Versioned`)** | `PUT /v1/entities/{id}`, `PATCH /v1/entities/{id}`, `DELETE /v1/entities/{id}`, `GET/POST/DELETE /v1/entities/{id}/drafts`, `GET /v1/entities/{id}/history`, `GET /v1/entities/{id}/diff`, `POST /v1/entities/{id}/restore`, `GET/POST /v1/entities/{id}/releases`, `PATCH /v1/entities/{id}/releases/{rid}`, `GET /v1/entities/{id}/releases/{rid}/preview`, `POST /v1/entities/{id}/releases/{rid}/approve`, `POST /v1/entities/{id}/releases/{rid}/revoke`, `POST /v1/entities/{id}/releases/{rid}/resolve-conflict`, `POST /v1/entities/{id}/hotfix`, `POST /v1/entities/{id}/overlays`, `POST /v1/entities/{id}/overlays/{oid}/approve`, `GET /v1/approvals/inbox`, `GET /v1/upcoming`, `GET /v1/problems` |
| **Kampanie wieloencyjne** | `POST /v1/campaigns`, `GET /v1/campaigns`, `GET /v1/campaigns/{cid}`, `PATCH /v1/campaigns/{cid}` (nazwa, `effective_at`, `effective_until`), `POST /v1/campaigns/{cid}/revoke`; wydanie dodaje się do kampanii przez `POST /v1/entities/{id}/releases` z `campaign_id`, a wprowadza je zegar serwera |
| **Szybkie dane (`MutableFast`)** | `GET /v1/fast/{id}`, `PUT /v1/fast/{id}`, `PATCH /v1/fast/{id}` |
| **Ledger (`AppendOnly`)** | `POST /v1/ledger/{id}`, `GET /v1/ledger/{id}` (historia + `?latest=true`) |
| **Batch / ImpEx** | `POST /v1/batch/plan`, `POST /v1/batch/apply` (opcjonalne `?campaign_id=...` / `X-Target-Campaign-Id`) |
| **Media** | `POST /v1/media/uploads`, `POST /v1/media/presign`, `GET /v1/media/{id}` (`?download=1`, `?presign=1`), `DELETE /v1/media/{id}` (`409` in-use / `?force=true`) |
| **Audyt & Integracje** | `GET /v1/audit`, `GET /v1/audit/payload/{id}`, `GET /v1/outbox`, `POST /v1/migrations/export`, `POST /v1/migrations/plan`, `POST /v1/migrations/apply` |

---

## 10. Mapa drogowa realizacji (Kamienie milowe M1–M6)

Każdy kamień milowy jest pionowym, kompletnym przyrostem kończonym pełną bramką jakości (`blood check` + `blood lint` `0` + `blood test` 100% + aktualizacja docs i przykładów):

- **M1 — Kontrakt JSON 1:1 z TS/Zod + prawdziwy `Clock` + pełne HTTP CRUD/Draft/Fast/Ledger** — ✅ **ZREALIZOWANE (`54/54` testów, `0` lintów)**
  - Warstwa projekcji ([`projection.blood`](../projection.blood)): bezalokacyjne strumieniowe renderowanie zagnieżdżonego JSON-a 1:1 z TS/Zod oraz rzadkie `PATCH` (`upsert`/`remove`/`order`, `null` → Tombstone) z delta-aware walidacją (`validate_fields_delta_with_mode`: **`53.2 µs`** mediany na stronie **600 KB / 120 bloków**, **35× szybciej** niż pełny `PUT` i **9 000× mniej danych po sieci**).
  - Prawdziwy zegar: `BdApiLive(cfg)` (`std.sys.Clock`, `ApiConfig.production()`) w `serve` + czysty deterministyczny `BdApi(cfg)` w testach.
  - Tryb walidacji `draft` (`publish_blockers` dla `required` + cross-field `ContentValidator`) vs `strict` (twarde `422`).
  - Endpointy: `GET/PUT/PATCH /v1/entities/{id}` (`?meta=origins`, `?mode=draft|strict`, `?overlay=...`, `?return=ack|data`, `X-Expected-Rev`), `GET/PUT/PATCH /v1/fast/{id}`, `GET/POST /v1/ledger/{id}`.
- **M2 — Jeden spójny model publikacji i czasu (wydania pod `/v1/entities`)** — ✅ **ZREALIZOWANE (`56/56` testów, `0` lintów)**
  - Unifikacja odczytu w [`engine.blood`](../engine.blood) (`resolve_entity` i `next_scheduled_transition`): `GET /v1/entities/{id}?as_of=...` oraz `GET /v1/rendered/{id}?as_of=...` natywnie czytają `ReleaseChain`, wyliczają dynamiczny `Cache-Control: max-age` z `next_transition` i automatycznie unieważniają snapshoty przy każdym zapisie łańcucha (`save_chain_audited`).
  - Pełne HTTP workflow w [`api_releases.blood`](../api_releases.blood): `GET/POST /v1/entities/{id}/releases` (z auto-bootstrapem z Live), `GET .../preview` (`PreviewToken` + `seen_pred` + `conflicts`), `POST .../approve`, `POST .../revoke` (pre-entry `disarmed` + post-entry chirurgiczny `rolled_back` / `withdrawn`), `POST .../resolve-conflict`, `POST /v1/entities/{id}/hotfix` (`K2-2`), `POST /v1/entities/{id}/overlays` (`K2-3`), oraz synchronizacja bezpośrednich `PUT`/`PATCH` z istniejącym łańcuchem.
- **M3 — Indeksy wtórne, `unique: true` i listowanie z paginacją kursorową** — ✅ **ZREALIZOWANE (`60/60` testów, `0` lintów)**
  - `indexed: true`, `unique: true` i `unique_per_scope: true|false` w [`FieldSpec`](../schema.blood) (eksportowane w `FieldSpecDto` / `GET /v1/schema?format=json`) oraz przenośny enkoder w [`index.blood`](../index.blood).
  - Atomowa obsługa indeksów i ograniczeń `unique` w [`storage.blood`](../storage.blood), endpoint `GET /v1/collections/{col}/entities`, uproszczenie Tutoriala 05.
- **R1 — Reset rdzenia: Jedno źródło prawdy (`EntityHead`), znormalizowany `Storage`, osobny `ReadCache` i kryptograficzny SHA-256 audyt** — ✅ **ZREALIZOWANE (`63/63` testów, `0` lintów)**
  - **Jedno źródło prawdy (`EntityHead` + znormalizowane tabele delta-only):** likwidacja split-brain `ref:live` vs `ReleaseChain` oraz 30–50 MB blobów na dokumentach 600 KB (`EntityHead` z `version` CAS + `revisions` z checkpointem co 32 delty + znormalizowane `timeline_events`, `releases`, `time_overlays`, `drafts` w [`model.blood`](../model.blood) i [`temporal.blood`](../temporal.blood)).
  - **Wzorzec C (*Scheduled Publisher + Read-Catch-Up*):** `EntityHead.next_transition_at` + `Storage.list_due_transitions(now, limit)` + atomowa promocja (`promote_due_entity` / `promote_due_transitions`, wołana przez `serve` przy starcie i co sekundę, przy zapisie do encji oraz przez CLI `promote-due`) aktualizująca `EntityHead`, indeksy i `OutboxEvent`y przy wybiciu `effective_at` + dokładny odczyt co do milisekundy (`compute_effective_scope`).
  - **Smukły, przenośny `service Storage` (17 metod):** jedna transakcja `Storage.commit(tx)` z per-encji `version` CAS, bezpiecznym wielozakresowym `UniqueClaim` (`unique_per_scope: false`), dokładnym dowolnej precyzji enkoderem `Decimal` ([`index.blood`](../index.blood)), kursorowymi `query_collection`/`query_audit`/`query_ledger`, bez `LiveSnapshot`/`publish_epoch` (wydzielone do [`read_cache.blood`](../read_cache.blood)).
  - **SHA-256 audyt per encja/strumień ([`audit.blood`](../audit.blood)):** kryptograficzny `std.crypto.sha256` (`"sha256:<64-hex>"`) bez globalnej blokady `meta:audit_head` w PostgreSQL/MongoDB + kursorowe `query_audit_page` i strumieniowe `verify_audit_chain`.
  - **`CallerIdentity` (wiele ról + claims)** zamiast 5-rolnego `Role` (exact matching na custom rolach — `Reviewer` nie podrobi `"admin"`/`"cfo"`), `GovernanceOptions` (`require_distinct_approver` 4-eyes + `allow_hotfix_bypass` logowane jako `hotfix.break_glass`), `POST .../overlays/{oid}/approve`, twarda ochrona `GET /v1/ledger/{id}` i wszystkich privileged reads w `IdentityMode.Strict`, oraz usunięcie martwych duplikatów PoC (`ScheduledRef`, `ApprovalPolicy`/`Attestation`, `CommandRunner`, płaski `skeleton.blood`).
  - **Zestaw regresyjny R1 ([`r1_reset_tests.blood`](../r1_reset_tests.blood)):** 8 testów E2E zamykających wszystkie 6 błędów z GitHub Issue #1 + 300 kolejnych `PATCH`y (checkpointy co 32), promocję Wzorca C do indeksów i Outboxa, wielozakresowe `UniqueClaim` (`Memory` + `Kv`), dokładne sortowanie `Decimal` i paginowany SHA-256 audyt.
- **R2 — Jedna brama zapisu i odczytu (`CommandGateway` + `QueryService`) oraz docelowy kontrakt HTTP pod UI** — ✅ **ZREALIZOWANE (`69/69` testów, `0` lintów)**
  - **Jedna brama zapisu i odczytu ([`writes.blood`](../writes.blood), [`gateway.blood`](../gateway.blood)):** egzekwuje identycznie na wszystkich drzwiach (`PUT`/`PATCH`, `POST /drafts`, `POST/PATCH /releases`, `approve`, `revoke`, `resolve-conflict`, `hotfix`, `overlays`, `overlays/approve`, `PUT/PATCH /fast`, `POST /ledger`) kolejność AuthN (`401`) → AuthZ (`403`) + SHA-256 denial audit, `require_distinct_approver` (4-eyes), `ETag: "v:<n>"` + `If-Match`/`X-Expected-Version` CAS oraz uniwersalny `X-Idempotency-Key` (replay `X-Idempotency-Replayed: true` z zerem duplikatów audytu i `409 idempotency_conflict`, trwały na `Storage.Kv`).
  - **Wielobłędowa walidacja `422` ([`schema.blood`](../schema.blood) + [`gateway.blood`](../gateway.blood)):** `collect_document_validation` i `gw_validate_document` zwracają w jednym przebiegu wszystkie błędy formularza (`errors: [{ path, code, message, params }]`, z zachowaniem `error: "schema_violation"`).
  - **Brakujące workflow pod UI:** dedykowany `POST /v1/entities/{id}/drafts` (`ValidationMode.Draft` + `publish_blockers`), edycja zaplanowanego wydania w miejscu `PATCH /v1/entities/{id}/releases/{rid}` (podbicie `epoch`, unieważnienie starych podpisów przy zmianie `delta_hash`, audyt `"release.edit"`) oraz ustrukturyzowany diff `changes: [{ path, before, after }]` w `ReleasePreviewResponseDto`.
  - **Zunifikowany `QueryService` + `ReadCache`:** `GET /v1/entities/{id}`, `GET /v1/rendered/{id}` i `POST /v1/mget` wspólnie zwracają 1:1 zagnieżdżony JSON TS/Zod + `ETag` (spójny na `MISS` i `HIT` dzięki `CachedResponse.version` w [`read_cache.blood`](../read_cache.blood)) z natychmiastową inwalidacją oraz jawnym fallbackiem `?format=flat`.
  - **Test Macierzowy CI ([`r2_matrix_tests.blood`](../r2_matrix_tests.blood)):** 6 macierzy E2E weryfikujących wielobłędowe `422`, uniwersalny `X-Idempotency-Key` (w tym restart `Storage.Kv`), `ETag`/`If-Match` CAS, workflow `drafts` + `PATCH /releases/{rid}` + `changes`, spójny `QueryService`/`ReadCache` oraz `401`/`403`/4-eyes/SHA-256 na wszystkich endpointach.
- **R3 — Bogatszy model treści (z auto-generowaniem czytelnych ID), Kampanie wieloencyjne i brakujące API pod UI** — ✅ **ZREALIZOWANE (`75/75` testów, `0` lintów)**
  - **Bogatszy model treści ([`schema.blood`](../schema.blood), [`projection.blood`](../projection.blood), [`typegen.blood`](../typegen.blood)):** `FieldType.DateTime` (ścisły UTC ISO-8601 + sortowanie chronologiczne w indeksach), `FieldType.RefList { target_collection, min_items, max_items }`, `FieldType.RichText { max_nodes, allowed_ref_collections }` (typowane AST `RichTextNode[]` z `ref_link` rozwiązywanym w `/v1/rendered` i `used-by`), hierarchiczne podlisty w blokach (`BlockSchema.sublists: Vec<KeyedMapSchema>` ze sparse `PATCH` `upsert`/`remove`/`order`), czytelne bezkolizyjne auto-ID (`banner_1`, `slide_1`) przy pominięciu `id`, oraz opcjonalne metadane UI (`UiFieldMeta { label, description }` w `GET /v1/schema?format=json|ts|zod`, JSDoc i Zod `.describe(...)`).
  - **Kampanie wieloencyjne + indeksy reverse-ref i inbox ([`model.blood`](../model.blood), [`storage.blood`](../storage.blood), [`temporal.blood`](../temporal.blood), [`batch_engine.blood`](../batch_engine.blood)):** `CampaignRecord` z polityką `Atomic` (wszystkie encje wchodzą razem dopiero gdy każda jest `Armed` i bez konfliktów, włącznie z blokadą na Read-Catch-Up!) vs `Partial`, atomowe stagingowanie całego wsadu Batch do kampanii (`POST /v1/batch/apply?campaign_id=...` / `X-Target-Campaign-Id`), oraz 4 przenośne metody `Storage` (`get_campaign`, `list_campaigns`, `list_reverse_refs`, `list_pending_approvals`) utrzymujące atomowo indeksy `revref:` i `pend:` w `Storage.Memory` i `Storage.Kv`.
  - **14 endpointów pod UI ([`api_r3.blood`](../api_r3.blood) + [`api_http.blood`](../api_http.blood)):** `GET/DELETE /v1/entities/{id}/drafts`, `GET /v1/entities/{id}/history`, `GET /v1/entities/{id}/diff`, `POST /v1/entities/{id}/restore` (z `409 RestoreNeedsApproval` dla chronionych pól), `GET /v1/entities/{id}/used-by`, `GET /v1/approvals/inbox` (z obsługą ról domenowych jak `cfo` i 4-eyes `can_approve`) oraz kampanie `/v1/campaigns/*` (utworzenie, odczyt, zmiana, odwołanie).
  - **Zestaw regresyjny R3 ([`r3_reset_tests.blood`](../r3_reset_tests.blood)):** 6 scenariuszy E2E (w tym trwałość kampanii i indeksów po restarcie `Storage.Kv` na `SimFs`).
- **M4 — Deklaratywny `AccessPolicy` (RBAC/ABAC) + OpenAPI 3.1 + typy `PATCH` w TS/Zod** — ✅ **ZREALIZOWANE (`80/80` testów, `0` lintów)**
  - **Deklaratywny, opcjonalny RBAC/ABAC ([`access.blood`](../access.blood), [`gateway.blood`](../gateway.blood), [`api_http.blood`](../api_http.blood), [`api_releases.blood`](../api_releases.blood), [`api_r3.blood`](../api_r3.blood)):** `AccessPolicy` (`new` z `allow_admin_bypass: true` lub zero-trust `strict_zero_trust`), `AccessEffect` (`Allow` | `Deny` z zasadą **Deny-wins** i domyślną odmową), `PrincipalMatch` (`Any`, `Role`, `Claim`, `Subject`, `All`, `AnyOf`), `AccessAction` (`Read`, `Preview`, `WriteDraft`, `Publish`, `Approve`, `Revoke`, `Hotfix`, `ReadAudit`, `Admin`), wzorce scope (`PL`, `PL/*`) oraz ochrona **na poziomie pól** (`price`, `blk:*.price`) na wszystkich drzwiach zapisu (`PUT`/`PATCH`, `drafts`, `releases`, `resolve-conflict`, `hotfix`, `overlays`, `restore`, `fast`, `ledger`, `batch/apply`), z czystą współpracą z `ApprovalRule` (`403 access_denied` + SHA-256 audyt `outcome: "denied"` vs `409`) oraz ochroną anti-spoofing (wycinanie nagłówków `__bd_*` w `X-Claims`).
  - **Automatyczny generator OpenAPI 3.1.0 ([`openapi.blood`](../openapi.blood)):** `GET /v1/openapi.json` (oraz alias `GET /v1/schema?format=openapi`) generujący poprawny JSON OpenAPI `3.1.0` z deklaratywnego katalogu `bd_route_specs()` (48 tras), `components.securitySchemes` (`ActorHeaders`, `BearerAuth`) oraz automatycznych schematów kolekcji `${Collection}`, rzadkich `${Collection}Patch`, metadanych `UiFieldMeta` (`title`/`description`) i dyskryminowanych unii bloków `oneOf` + `discriminator` z podlistami `sublists`.
  - **Pierwszoklasowe typy `PATCH` w TypeScript i Zod ([`typegen.blood`](../typegen.blood)):** `BlockPatchOp<T>`, `${Collection}Patch` (pola opcjonalne, `| null` dla `allow_tombstone: true`), `BdCollectionPatches`, `blockPatchOpSchema`, `${Collection}PatchSchema`, `${Collection}PatchInput` i `BdPatchSchemas`.
  - **Weryfikacja M4 ([`m4_access_openapi_tests.blood`](../m4_access_openapi_tests.blood) + Przykład 11 w [`examples.blood`](../examples.blood)):** 5 testów E2E + działający `example 11`.
- **M5 — Media (`FieldType.Media` + `service BlobStore` + `/v1/media/*`)** — ✅ **ZREALIZOWANE (`85/85` testów, `0` lintów)**
  - **Przenośny `service BlobStore` ([`blob_store.blood`](../blob_store.blood)):** 5 przenośnych operacji (`put`, `get`, `delete`, `presign_upload`, `presign_download`) + 3 warstwy: `BlobStore.Memory`, trwały `BlobStore.LocalFs` na `std.sys.Fs` (działa na dysku i deterministycznym `SimFs`, atomowy write+rename, ścisła obrona przed path-traversal `sanitize_blob_key`) oraz `BlobStore.PresignContract` (podpisane URL-e S3/GCS AWS4-HMAC-SHA256).
  - **`FieldType.Media { allowed_mimes, max_bytes }` ([`schema.blood`](../schema.blood), [`projection.blood`](../projection.blood), [`index.blood`](../index.blood), [`batch_model.blood`](../batch_model.blood)):** zapisywane jako `Val.Ref("media:...")` — automatycznie dziedziczy `merge3`, `used-by` i rozwiązywanie w `GET /v1/rendered/{id}`; waliduje istnienie i widoczność `media:*`, wzorce MIME (`image/*`, dokładne) oraz limit `max_bytes`, obsługuje round-trip `GET` → `PUT` (`MediaRef` lub string `"media:..."`).
  - **Endpointy `/v1/media/*` ([`api_media.blood`](../api_media.blood), [`api_http.blood`](../api_http.blood), [`main.blood`](../main.blood)):** `POST /v1/media/uploads` (surowe bajty binarne lub JSON `data_base64`/`data_text`, SHA-256, opcjonalne zlokalizowane `alt` przez `?scope=...`, `X-Idempotency-Key`, `AccessPolicy`, atomowy `EntityHead` + `OutboxEvent("media.uploaded")` + SHA-256 audyt), `POST /v1/media/presign`, `GET /v1/media/{id}` (metadane JSON + `?presign=1` lub surowe bajty `?download=1` z `Content-Type`, `ETag: "sha256:..."` i `Cache-Control: immutable`) oraz `DELETE /v1/media/{id}` z ochroną referencyjną **`409 media_in_use`** (chyba że `?force=true`); `BdApiWithBlobs(cfg)` + `BdApiLive(cfg)` podpięte pod `BlobStore.LocalFs` w `serve` z pełną kompatybilnością wsteczną `BdApi(cfg)`.
  - **Codegen & Weryfikacja M5 ([`typegen.blood`](../typegen.blood), [`openapi.blood`](../openapi.blood), [`m5_media_tests.blood`](../m5_media_tests.blood), Przykład 12 w [`examples.blood`](../examples.blood)):** `MediaRef` (TS), `MediaRefSchema` (Zod), `allowed_mimes`/`max_bytes` w introspect JSON i OpenAPI 3.1 (47 tras), 5 testów E2E + działający `example 12`.
- **M5.1 — Cykl życia kampanii (początek, koniec, przesunięcie, podgląd, odwołanie)** — ✅ **ZREALIZOWANE (`100/100` testów, `0` lintów)**
  - Jedna maszyna stanów wydania w [`lifecycle.blood`](../lifecycle.blood) i zegar w `serve`; `effective_until`, `PATCH /v1/campaigns/{cid}` i `?campaign=` w [`api_campaigns.blood`](../api_campaigns.blood). Zasady: [ADR-017](DECISIONS.md), opis: [`CONCEPTS.md`, sekcja 12](CONCEPTS.md).
  - Testy: [`campaign_lifecycle_tests.blood`](../campaign_lifecycle_tests.blood) + [Przykład 13](examples/13-campaign-lifecycle.md).
- **M5.2 — Istnienie encji i czas w rdzeniu** — ✅ **ZREALIZOWANE (`122/122` testów, `0` lintów)**
  - Wydanie wprowadza nową encję albo ją wycofuje, `DELETE /v1/entities/{id}`, `GET /v1/upcoming`, `GET /v1/outbox`, `FieldType.TimeRule` i `ref_value` w `RichText`. Zasady: [ADR-018](DECISIONS.md), opis: [`CONCEPTS.md`, sekcje 12 i 13](CONCEPTS.md).
  - Testy: [`presence_tests.blood`](../presence_tests.blood), [`feeds_tests.blood`](../feeds_tests.blood), [`time_rule_tests.blood`](../time_rule_tests.blood).
- **M5.3 — Jeden moduł zapisu** — ✅ **ZREALIZOWANE (`131/131` testów, `0` lintów)**
  - Wszystkie zapisy HTTP przechodzą przez [`writes.blood`](../writes.blood), a import i zegar używają tych samych funkcji `stage_*`. Zasady: [ADR-019](DECISIONS.md), testy: [`writes_tests.blood`](../writes_tests.blood).
- **M5.4 — Model formalny na prawdziwym kodzie** — ✅ **ZREALIZOWANE (`129/129` testów, `0` lintów)**
  - Model w [`lifecycle_verify_tests.blood`](../lifecycle_verify_tests.blood) sprawdza API HTTP, a nieużywany agregat `ReleaseChain` został usunięty. Zasady: [ADR-020](DECISIONS.md), opis: [`CONCEPTS.md`, sekcja 7](CONCEPTS.md).
- **M5.5 — Spójność w całym planie** — ✅ **ZREALIZOWANE (`144/144` testów, `0` lintów)**
  - Zapis sprawdza schemat i walidatory w każdej zaplanowanej chwili, problemy mają jeden opis, a surowość ustawia się per kolekcja. Zasady: [ADR-021](DECISIONS.md), opis: [`CONCEPTS.md`, sekcja 7](CONCEPTS.md), testy: [`consistency_tests.blood`](../consistency_tests.blood), [`presence_verify_tests.blood`](../presence_verify_tests.blood).
- **M6 — Transakcyjny Outbox i Migracje między środowiskami (`DEV → STAGE → PROD`)**
  - `ChangeBundle` (`export` / `plan` / `apply` z `schema_fingerprint`, wykrywaniem konfliktów i idempotentnością).
