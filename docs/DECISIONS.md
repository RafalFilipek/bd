# Decyzje architektoniczne (ADR)

Zapis najważniejszych decyzji projektowych podjętych w PoC `bd` — wraz z rozważanymi alternatywami i świadomymi kompromisami (trade-offs).

---

## ADR-001: Niemutowalne rewizje + rzadkie delty (Git-style) zamiast `Staged`/`Online`

- **Kontekst:** W klasycznych systemach enterprise (np. SAP Hybris `CatalogVersion: Staged → Online`) kopiowanie całego katalogu wprowadza duży narzut operacyjny i zniechęca redaktorów do używania stagingu. Z kolei proste „1 draft per dokument” nie wystarcza przy skoordynowanych kampaniach i hotfixach.
- **Decyzja:** Treści w trybie `Versioned` są **niemutowalnymi rewizjami** (`Revision { parent, patch }`), a stany publikacji są lekkimi wskaźnikami (`Ref`: `live`, `release/*`, `draft/*`, `ScheduledRef`). Ten sam mechanizm rzadkich delt obsługuje jednocześnie wymiary (`global` → `PL` → `PL/pl-PL`), drafty i zaplanowane kampanie.
- **Konsekwencje:**
  - `+` Zero tarcia w UI w prostym trybie (Edit → Publish), a jednocześnie pełna moc release'ów, hotfixów i podglądu w przyszłości.
  - `+` Konflikty na dużych komponentach (np. Tabela Ofertowa) wykrywane są na poziomie pojedynczych pól/wierszy (`merge3`).
  - `−` Wymaga projekcji zmaterializowanej dla gorącego ruchu `Live` (rozwiązane w ADR-005).

---

## ADR-002: Atestacje `Approve`/`Revoke` przypięte do `rev_id` (append-only)

- **Kontekst:** W CMS-ach z mutowalną flagą `status = "approved"` często występują krytyczne błędy: edycja po akceptacji nie kasuje statusu, cofnięcie akceptacji ściga się z publikacją, a utworzenie nowego draftu blokuje publikację już zaakceptowanej wersji.
- **Decyzja:** Akceptacje i cofnięcia są niemutowalnymi zdarzeniami `Attestation { rev_id, actor, at, kind }` przypiętymi do **konkretnego `rev_id`**. Polityka `ApprovalPolicy` jest opcjonalna per encja/kolekcja (`required_approvals = 0` wyłącza gating bez narzutu).
- **Konsekwencje:**
  - `+` Edycja zawsze tworzy nowy `rev_id` → stare akceptacje nigdy nie wyciekają na zmienioną treść.
  - `+` Można bezpiecznie otworzyć draft `R3` na bazie zamrożonego, zaakceptowanego `R2` bez psucia `R2`.
  - `+` Pełny ślad audytowy każdego podpisu i cofnięcia.
  - `−` Wyliczenie liczby aktywnych podpisów wymaga redukcji listy atestacji dla danego `rev_id` (dla pojedynczej rewizji to zazwyczaj kilka wpisów — O(k)).

---

## ADR-003: Znormalizowane `refs` + `POST /v1/mget` + `Cache-Tag` zamiast `depth=N`

- **Kontekst:** Ślepe rozwijanie relacji (`depth=3` jak w Payload CMS) przy dużych tabelach ofertowych i karuzelach powoduje wykładnicze puchnięcie JSON-a, duplikację powtarzających się obiektów (ikony, tagi, produkty), cykle oraz unieważnianie całego cache'a strony przy zmianie jednej ceny. Z kolei trzymanie samych ID bez mechanizmu dociągania wprowadza waterfall po stronie klienta.
- **Decyzja:** Domyślnie API zwraca same ID referencji (`Val.Ref`), a na jawne żądanie (`include=...`) dociąga wybrane relacje do płaskiej, zdeduplikowanej tablicy `refs` i wystawia nagłówek **`Cache-Tag`**. Dodatkowo udostępnia **`POST /v1/mget`** pod kliencki DataLoader.
- **Konsekwencje:**
  - `+` Brak duplikacji i brak cykli referencji w odpowiedzi HTTP.
  - `+` Klient sam wybiera strategię per relacja: wolno zmienne relacje bierze w `include` (zero waterfalla), a gorące (ceny/stany) w jednym zbiorczym `mget` z krótkim TTL.
  - `+` Precyzyjna inwalidacja CDN po nagłówku `Cache-Tag`.
  - `−` Klient musi złączyć `data` z mapą `refs` (trywialny lookup po `entity_id`).

---

## ADR-004: `service Storage` jako efekt w Bloodzie + atomowy `commit_batch` i `cas_ref`

- **Kontekst:** Platforma musi działać zarówno w startupie / devie (jedno binarium, zero opsów), jak i w korporacji (wymagane HA, replica sety, backupy PITR na PostgreSQL lub MongoDB).
- **Decyzja:** Cały rdzeń komunikuje się z bazą wyłącznie przez wąski efekt `service Storage` (26 operacji). W PoC zaimplementowano dwa adaptery: `Storage.Memory` (`caps: []`, indeksy `O(1)`) i `Storage.Kv` (wbudowany crash-safe LSM+WAL z `pkg/kv`). Operacja `commit_batch` zamyka w **jednym `WriteBatch` / locku**: sprawdzenie trwałej idempotentności, weryfikację CAS, zapis rewizji, aktualizację i usuwanie refów, unieważnienie snapshotów oraz zapis `IdempotencyRecord`.
- **Konsekwencje:**
  - `+` Logika biznesowa, testy i HTTP API nie zależą od konkretnej bazy.
  - `+` `Storage.Kv` daje ~**102k rev/s** w `commit_batch` (`97 ms` / 10 000 rev) i pełną deterministyczną testowalność awarii na `SimDisk`/`SimFs`.
  - `+` Kontrakt mapuje się bezpośrednio na `pkg/pg` (transakcja SQL + `UPDATE ... WHERE rev = $1`) oraz MongoDB (Replica Set + `findOneAndUpdate`).
  - `−` Zapytania analityczne/pełnotekstowe będą wymagały osobnej warstwy indeksów/projekcji po stronie adaptera.

---

## ADR-005: CQRS-lite Materialized Live Read z odwrotną inwalidacją zależności (`sdep`/`sfwd`), `valid_until` i `publish_epoch`

- **Kontekst:** Składanie 3 warstw wymiarów + łańcucha `parent` + kodowanie JSON dla 200-wierszowej Tabeli Ofertowej (79 KB JSON) zajmuje w locie ~187 µs i 257 alokacji. Dla podglądu przyszłości (`as_of`) jest to świetne, ale dla gorącego ruchu `Live` zbędne.
- **Decyzja:** Dodano warstwę pre-materializowanych snapshotów `LiveSnapshot` zapisujących gotowy JSON w surowym formacie ramkowanym (`valid_until\ncache_tags\njson_body`, bez podwójnego parsowania JSON) wraz z dwukierunkowymi indeksami zależności `sdep`/`sfwd` oraz monotoniczną epoką `publish_epoch` (eliminującą wyścig TOCTOU między odczytem a zapisem snapshotu). Każda publikacja, hotfix, cofnięcie czy harmonogram automatycznie unieważnia zależne snapshoty. Zapytania preview (`as_of != now`, `overlays`, `pins`) zawsze omijają cache.
- **Konsekwencje:**
  - `+` Czas odpowiedzi w `Storage.Memory` spada z **186.9 µs → 2.27 µs (82× szybciej)**, a alokacje w `Storage.Kv` z **257 → 8 (32× mniej)**.
  - `+` Zaplanowana zmiana (`ScheduledRef`) ogranicza `valid_until` snapshotu oraz nagłówek `Cache-Control: max-age`, więc CDN i cache nigdy nie podadzą przeterminowanej treści po granicy czasu.
  - `−` W przyszłym trybie wielowęzłowym (klaster) inwalidacja `sdep` musi rozchodzić się przez pub/sub (np. PostgreSQL `LISTEN/NOTIFY` lub Redis).

---

## ADR-006: 3 generyczne tryby kolekcji + Schema-as-Code bez domen w rdzeniu

- **Kontekst:** System ma obsługiwać CMS, PIM, CRM i zarządzanie zgodami (RODO), ale zaszywanie logiki domenowej (np. dedykowanego „modułu zgód”) w rdzeniu prowadzi do sztywności i długu technicznego.
- **Decyzja:** Zamiast modeli domenowych rdzeń dostarcza **Schema-as-Code** (`SchemaRegistry` z wzorcami wildcard `row:*.price` i typowanymi `Ref`) oraz **3 generyczne tryby kolekcji**: `Versioned`, `MutableFast` i `AppendOnly` (z opcjonalnym `content_rev_ref`).
- **Konsekwencje:**
  - `+` Zgody RODO, audyt i logi CRM powstają czysto deklaratywnie na `AppendOnly` + `content_rev_ref` do `Versioned` regulaminu.
  - `+` Szybko zmieniające się stany/ceny (`MutableFast`) nie płacą narzutu grafu rewizji.
  - `+` Literówki w polach i wiszące referencje są odrzucane przed zapisem (`SchemaViolation` / `ModeMismatch`).

---

## ADR-007: Formalna weryfikacja `verify.conform`, mutation gates i chaos `SimFs` jako bramka jakości

- **Kontekst:** Maszyny stanów publikacji (akceptacje, cofnięcia, draft na zaakceptowanej wersji, równoległe hotfixy) są źródłem najtrudniejszych bugów produkcyjnych, których testy jednostkowe często nie wykrywają.
- **Decyzja:** Jako stały element `blood test` utrzymujemy:
  1. Wyczerpujący model checking (`verify.spec.explore`) cyklu życia wydania,
  2. **Conformance testing (`verify.spec.conform`)** który po każdej akcji porównuje model z **prawdziwym API HTTP** (ADR-020),
  3. **Mutation gates (`verify.assert_all_break`)** z celowo zepsutymi wariantami modelu,
  4. Property-based testing (500 prób: `merge3`, losowe historie wydań, permutacje Batch) i deterministyczne scenariusze awarii dysku (`SimDisk` + `SimFs`, w tym atomowy `commit_batch`).
- **Konsekwencje:**
  - `+` `verify.conform` wykrył już realne rozjazdy w semantyce `live`, `hotfix` oraz brakującą blokadę publikacji `R3` opartego na skonfliktowanym `R2`.
  - `+` Cały pakiet (włącznie z formalnymi dowodami i chaosem dyskowym) wykonuje się lokalnie w kilkanaście sekund.
  - `−` Każda zmiana reguł workflow wymaga spójnej aktualizacji modelu w `lifecycle_verify_tests.blood` (co jest celową barierą bezpieczeństwa).

---

## ADR-008: Agregat `ReleaseChain` — zastąpiony przez ADR-017 i ADR-020

- **Kontekst:** Wiele kampanii i pilnych poprawek dotyka tego samego elementu w różnych terminach.
- **Decyzja (nieaktualna):** Jeden agregat trzymał całą oś czasu elementu i pełną treść każdego przyszłego wydania. Dziś wydania są osobnymi rekordami z rzadką łatą, a ich stan zmienia tylko [`lifecycle.blood`](../lifecycle.blood).
- **Co zostało:** zasady `K2-1`..`K3-3`, opisane w [`CONCEPTS.md`, sekcja 7](CONCEPTS.md). Dawna `K2-5` (cofnięcie, które łamie walidatory, wycofywało element) nie została, a w `K2-1` późniejsze wydanie nie czeka już na wcześniejsze.

---

## ADR-009: Deklaratywne reguły akceptacji (`ApprovalRule`), kanoniczny `PreviewToken` i `ContentValidator`

- **Kontekst:** Stała liczba akceptacji (np. "zawsze 2 recenzentów") nie odpowiada realnym procesom biznesowym (zmiana ceny o >10% wymaga CFO, zmiana `seo.*` wymaga SEO, a literówka w opisie nie wymaga żadnej akceptacji). Równocześnie okno przeglądarki recenzenta mogło zostać otwarte przed zmianą bazy lub konfiguracji reguł.
- **Decyzja:** W [`rules.blood`](../rules.blood) wprowadziliśmy reguły akceptacji ewaluowane wyłącznie na różnicy pól (`FieldDiff` — zero kodu użytkownika w regułach), pełny `config_hash` reguł i walidatorów oraz jedną funkcję `compute_preview_token` (`pt1:...`, z prefiksowaniem długości pól). W [`validators.blood`](../validators.blood) dodaliśmy 8 deklaratywnych walidatorów UTF-8 (`RequiredField`, `RequiredIf`, `TextMinLen`, `TextMaxLen`, `NonNegativeMoney`, `IntRange`, `AllowedValues` i ogólna `Rule`) sprawdzanych przy zapisie i w całym planie (ADR-021).
- **Konsekwencje:**
  - `+` Zero pasujących reguł = zero narzutu i natychmiastowe uzbrojenie wydania.
  - `+` Nieaktualny preview (`base_hash`, `epoch`, `config_hash`) jest twardo odrzucany.

---

## ADR-010: Bajtowe szkielety JSON (`JsonSkeleton`) i `Storage`-keszowane `render_entity_stitched`

- **Kontekst:** Renderowanie strony z 30 ofertami przez klasyczny populate (odczyt 31 encji + mapy + serializacja JSON na każdy request) niepotrzebnie powtarza parsowanie i kodowanie JSON dla niezmiennych szablonów i liści.
- **Decyzja (zaktualizowana w Resecie R1):** W [`read_cache.blood`](../read_cache.blood), [`projection.blood`](../projection.blood) i endpointcie `GET /v1/rendered/{id}` ([`api_http.blood`](../api_http.blood)) odseparowaliśmy warstwę cache (`service ReadCache`: `ReadCache.Memory` / `ReadCache.Noop`) od warstwy trwałości `service Storage`, zachowując pełne escapowanie RFC 8259, cytowanie `Val.Money` jako JSON string, ochronę przed cyklami, `valid_until` oraz odwrotną inwalidację per encja.
- **Konsekwencje:**
  - `+` `service Storage` nie przechowuje już zserializowanych snapshotów ani `publish_epoch` (100% przenośny na PostgreSQL i MongoDB).
  - `+` Spójność referencyjna z `ReadContext` (działa identycznie dla Live, `pins` i podglądu przyszłości `as_of`).
  - `−` Wymaga zachowania kanonicznej listy `Cache-Tag` dla unieważniania CDN/cache po zmianie dowolnego liścia.

---

## ADR-011: Obowiązkowa trwała idempotentność (`Storage.get_idempotency` + `Storage.commit`, właściwość `P1b`)

- **Kontekst:** Ponawianie żądań sieciowych (retry po timeoutach, podwójne kliknięcia w UI) w systemach z akceptacjami i hotfixami bez idempotentności prowadzi do duplikatów zdarzeń i niespójnych błędów.
- **Decyzja (zaktualizowana w Resecie R1):** Trwały store [`Storage.get_idempotency` / `Storage.commit`](../storage.blood) wymusza niepusty `idempotency_key` i `request_hash` atomowo w tej samej transakcji zapisu (usunęliśmy redundantny in-memory `CommandRunner`). Powtórzone wywołanie z tym samym kluczem i hashem zwraca zapisany wynik bez ponownego wykonania; inny hash zwraca `IdempotencyConflict`; błąd wykonania nie zostawia żadnego śladu (`P1b`).

---

## ADR-012: Headless Batch / ImpEx (`bloodpex` w Blood `0.0.25`) nad kluczami biznesowymi zamiast indeksów JSON Patch

- **Kontekst:** Edycja masowa (oferty, schodki cenowe, naklejki, listy) wymaga zarówno prostego wklejania tabel z Excela/UI, jak i zwięzłego skryptu dla zaawansowanych użytkowników — ale bez ryzyka klasycznego ImpExa i bez kruchości indeksów tablicowych `/0/prices/1/amount`.
- **Decyzja:** Zintegrowaliśmy silnik wsadowy ([`batch_model.blood`](../batch_model.blood), [`batch_table.blood`](../batch_table.blood), [`batch_script.blood`](../batch_script.blood), [`batch_engine.blood`](../batch_engine.blood)) bezpośrednio z jądrem `bd`, rezygnując z osobnego celu WASM na rzecz czystego, szybkiego API headless (`POST /v1/batch/plan`, `POST /v1/batch/apply`):
  1. **Jeden IR (`BatchProgram`):** tabele TSV (z wierszem domyślnym `*`, formułami w komórkach, inline schodkami `1-6: 30; 7-24: 85` i kolumną `Pozycja`) oraz skrypt arkuszowy przechodzą identyczny graf zależności, 6-poziomowe pierwszeństwo, solver fixpoint `* if` i walidacje.
  2. **Stabilne klucze biznesowe i leniwe ładowanie `O(1)`:** schodki cenowe są adresowane kluczami `price:<od>-<do>.amount`, a plany bez `*`/`Pozycja` ładują wyłącznie jawnie wskazane encje (`11.1 µs` dla 1 oferty w katalogu 1 000 ofert).
  3. **Trwała idempotentność i atomowy `commit_batch`:** `POST /v1/batch/apply` sprawdza trwały `Storage.get_idempotency` przed ponownym planowaniem, a przy pierwszym zapisie wykonuje CAS + rewizje + usunięcia + inwalidację + zapis rekordu idempotentności w jednym `Storage.commit_batch`.
- **Weryfikacja:** 150-próbowy PBT niezależności od kolejności bloków i linii (`* if` + `ClearPrefix`), testy wielokomórkowych błędów PL z podpowiedziami Levenshteina, cykli zależności, konfliktów równorzędnych, nakładających się schodków z `Storage`, oraz testy HTTP `plan`/`apply`/retry/governance.

---

## ADR-013: Zunifikowany potok zapisu z governance, zegar autorytatywny serwera i natywny LCA `merge3`

- **Kontekst:** Kompleksowy audyt jakości (fale 1–3) ujawnił jeden strukturalny rozjazd architektoniczny: jądro `engine.blood`, ówczesny agregat `ReleaseChain` oraz moduł `Batch/ImpEx` wyrosły jako 3 niezależne ścieżki zapisu (z różnym podejściem do idempotentności, uprawnień, reguł akceptacji, walidacji `SchemaRegistry`, atomowości i zegara HTTP).
- **Decyzja:** Zespoliliśmy ścieżki wokół wspólnego kontraktu jądra:
  1. **Jedna atomowa prymitywa transakcyjna (`Storage.commit_batch`):** wszystkie wieloencyjne zapisy (`ingest_live_batch`, `apply_batch_plan`) przechodzą przez pojedynczą atomową transakcję obejmującą idempotentność, CAS, rewizje, refy/usunięcia i inwalidację snapshotów.
  2. **Spójne governance w HTTP i Batch:** `POST /v1/batch/plan` i `/v1/batch/apply` zawsze egzekwują `SchemaRegistry`, `ContentValidator`, `ApprovalRule` (np. obniżka ceny `>= 30%` wymaga roli `pricing`) oraz `ApprovalPolicy` z `Storage`, a nie tylko RBAC na bramce HTTP.
  3. **Natywny LCA `merge3` w `publish_live_cas`:** wykrywanie konfliktów z równoległym hotfixem jest wymuszane w samym `engine.blood`, a nie w testach czy kliencie.
  4. **Autorytatywny zegar serwera w HTTP:** klient nie może podszywać się pod przyszłość przez `?now=` ani `payload.now`; jedynym źródłem bieżącego czasu jest konfiguracja serwera (`ApiConfig.server_now` w `BdApi`).
- **Konsekwencje:**
  - `+` Brak „bocznych drzwi” (bypassów governance, niestabilnego idempotency w RAM czy częściowych zapisów po awarii dysku).
  - `+` Import może też zaplanować zmiany jako wydania kampanii (`target_campaign_id`).

---

## ADR-014: Zewnętrzne wiązanie tożsamości (`PrincipalRef` + `on_behalf_of`), atomowy `AuditEvent` hash-chain i `IdentityMode.Strict`

- **Kontekst:** Działy bezpieczeństwa i compliance (CMS + systemy zgód RODO / BOK) wymagają pełnej odpowiedzi na pytania *kto, co, kiedy, z jakiego kanału, na czyją rzecz, z jakim dowodem i na jakiej wersji treści* — w szczególności przy działaniach delegowanych (np. konsultant BOK wycofujący zgodę klienta po rozmowie telefonicznej), przy jednoczesnym zachowaniu spójności z firmowym systemem Identity (IdP/CIAM) i braku domenowych tabel użytkowników w rdzeniu `bd`.
- **Decyzja:** W [`audit.blood`](../audit.blood), [`storage.blood`](../storage.blood) (30 operacji) i [`api_http.blood`](../api_http.blood) wprowadziliśmy generyczny, tamper-evident dziennik audytowy:
  1. **`PrincipalRef { idp, subject, display, kind }` + `AuditContext { actor, on_behalf_of, auth_context, channel, correlation_id, ticket_ref, reason, at }`:** `bd` nie zarządza kontami; wiąże każde zdarzenie z niemutowalnym `(idp, subject)` z firmowego IdP/CIAM oraz opcjonalnym podmiotem delegacji `on_behalf_of` (np. konsultant `corp-oidc:emp-402` działający w imieniu `ciam:cust-7781` z `ticket_ref: "call-rec:..."`).
  2. **Atomowość w `Storage` + łańcuch hashy (`prev_hash -> event_hash`):** `Storage.commit_batch` (Batch/CMS + archiwizacja surowego pliku TSV/skryptu) (wszystkie tryby kolekcji, także `AppendOnly`) zapisuje mutację i zapieczętowany `AuditEvent` w **jednym `kv.WriteBatch`**. `verify_audit_chain()` wykrywa usunięcie, przestawienie lub zmianę choćby jednego bajtu na dysku.
  3. **Ścisła bramka HTTP (`BdApi(ApiConfig.strict(...))`) i fail-closed odmowy:** tryb produkcyjny odrzuca żądania bez zweryfikowanych nagłówków bramki (`X-Actor-Idp` + `X-Actor-Sub`) kodem `401 Unauthorized`, loguje odmowy (`outcome: "denied"`), a odczyt audytu (`GET /v1/audit`, `GET /v1/audit/payload/{id}`) jest dostępny wyłącznie dla `Reviewer`/`Admin` (`private, no-store`).
  4. **Deklaratywna polityka audytu w `CollectionSchema.audit` (`AuditPolicy`):** kolekcje `MutableFast` mogą zostać ciche (`Default`), audytować każdy zapis (`AllWrites`) albo audytować wyłącznie realną zmianę wartości wybranych pól/wzorców (`OnlyFields(["desc:*", "channel:*"])`) bez szumu z częstych synchronizacji stanów z ERP.
- **Konsekwencje:**
  - `+` Pełna spójność z korporacyjnym IdP/CIAM i jedno zapytanie DSAR (`?principal_sub=...&verify=true`) łączące akcje własne klienta i działania delegowane przez BOK.
  - `+` Zero narzutu na gorącej ścieżce odczytu (`GET /v1/entities`, `GET /v1/rendered`).
  - `−` Wymaga wystawienia `bd` za bramką OIDC/mTLS, która strippuje nagłówki `X-Actor-*` / `X-On-Behalf-*` od klienta i wstrzykuje zweryfikowane wartości z tokena JWT.

---

## ADR-015: Pełne odcięcie rdzenia Batch i HTTP od zahardkodowanych domen (`RangeSeriesSpec` + `BatchRegistry` + jedno `BdApi`)

- **Kontekst:** Po porcie silnika wsadowego z `bloodpex` w kodzie rdzenia (`batch_*.blood`, `api_http.blood`) pozostały zahardkodowane pojęcia z domeny telekomowej/ofertowej (`Oferty`, `Oferty › Ceny`, `price:`, `Od miesiąca`, `Do miesiąca`, `Kwota`, `Jednostka`, `PriceTiers`, `default_offer_batch_dictionary`, `default_http_offer_*`) oraz 4 historyczne warstwy `CmsApi*`, co kłóciło się z założeniem generycznego silnika danych (CMS / PIM / CRM / logistyka / zgody).
- **Decyzja:** Całkowicie usunęliśmy domeny biznesowe z rdzenia i zunifikowaliśmy warstwę HTTP:
  1. **`RangeSeriesSpec` + `BatchColumnKind.RangeSeries` + `RangeItem { from_val, to_val: Option<u64>, value }`:** zamiast specjalnego typu `PriceTiers` i limitu `from >= 1`, aplikacja deklaruje dowolną liczbę serii przedziałów liczbowych (0-based lub 1-based, typ wartości `Money`/`Int`/`Bool`/`Text`, dowolne etykiety kolumn i podtabeli, dowolny prefiks klucza `key_prefix` oraz opcjonalne pole metadanych `meta_sub_field` z `default_meta`).
  2. **`BatchProfile` + `BatchRegistry` + jedna warstwa `BdApi(cfg: ApiConfig)`:** zastąpiliśmy 4 historyczne warstwy `CmsApi*` jednym domenowo-agnostycznym `BdApi(cfg)` z konstruktorami `ApiConfig.dev()` i `ApiConfig.strict(server_now)`. HTTP API rozwiązuje kolekcję dynamicznie z wstrzykniętego rejestru (`?collection=<name>`), a domyślny pusty rejestr zwraca `404`.
  3. **Izolacja konfiguracji przykładowej:** `demo_offer_batch_dictionary()`, `demo_offer_batch_profile()` i `demo_offer_batch_registry()` zostały przeniesione wyłącznie do [`examples.blood`](../examples.blood) (używane przez przykłady, benchmarki i `--seed-demo`).
- **Weryfikacja:** Audit `rg` na wszystkich 13 plikach rdzenia (`0` wystąpień logiki domenowej) oraz nowy test domeny nietelekomowej — **Logistics Shipping Zones** (`Strefy` / `Strefy › Stawki`, `zone:`, `rate:0-50.cost`, `Int`, `default_meta: "PLN"`, `?collection=shipping_zones` + `404` na niezarejestrowanym `BdApi(ApiConfig.dev())`) w [`batch_tests.blood`](../batch_tests.blood).

---

## ADR-016: Globalny kompozytowy Schema-as-Code (`Enum`, `StringList`, `GroupSchema`, `KeyedMapSchema`, `BlockGroupSchema`) i codegen TypeScript / Zod / JSON (`GET /v1/schema`)

- **Kontekst:** Płaski schemat 5 typów prymitywnych i luźnych wildcardów (`comp:*`) wystarczał dla prostych encji, ale nie dawał silnego typowania wariantów bloków (jak `blocks` w PayloadCMS), zamkniętych słowników (`Enum`), struktur zagnieżdżonych (`seo.*`, `contact.*`) ani jednego źródła prawdy dla generowania typów **TypeScript**, walidatorów **Zod** na frontendzie i przyszłego **OpenAPI 3.1** — globalnie dla wszystkich domen (CMS, PIM, CRM, Zgody).
- **Decyzja:** Rozszerzyliśmy [`schema.blood`](../schema.blood) i dodaliśmy [`typegen.blood`](../typegen.blood) oraz integrację w [`api_http.blood`](../api_http.blood) i [`batch_model.blood`](../batch_model.blood):
  1. **Kompozytowe typy na płaskiej reprezentacji kluczowanej:** dodaliśmy `FieldType.Enum`, `FieldType.StringList`, `GroupSchema`, `KeyedMapSchema` oraz dyskryminowane unie **`BlockGroupSchema` / `BlockSchema`**. Dane na dysku nadal leżą pod stabilnymi kluczami (`seo.title`, `tier:b2b.price`, `comp:hero.type` + `comp:hero.title` + `components_order`), dzięki czemu zachowujemy bezkonfliktowy `merge3`, rzadkie warstwy i18n/rynku i wildcard `ApprovalRule` (`comp:*.price`), przy jednoczesnej **100% twardej walidacji per-wariant** (`422` na obcym polu, nieznanym typie bloku, braku wymaganego pola czy wiszącym ID w `order_field`).
  2. **Single Source of Truth → JSON / TypeScript / Zod (`GET /v1/schema`):** `ApiConfig.schema: Option<SchemaRegistry>` egzekwuje ten sam schemat globalnie (w tym na `POST /v1/ledger/{id}`) i wystawia `GET /v1/schema?format=json` (bezstratne `SchemaIntrospectionDto`, gotowe pod OpenAPI 3.1), `?format=ts` (dyskryminowane unie `*Block`, `EntityRef<T>`, `MoneyString`, `BdCollections`) oraz `?format=zod` (`z.discriminatedUnion("type", [...])`, `z.enum`, `.strict()`, `BdSchemas`).
  3. **Zero duplikacji z Batch/ImpEx:** `BatchDictionary.register_schema_fields(col)` automatycznie wyprowadza typowane kolumny (w tym `comp:*.price` jako `Money`) wprost z `CollectionSchema`.
- **Weryfikacja:** [`typegen_tests.blood`](../typegen_tests.blood) (4 domeny w jednym rejestrze: CMS + PIM + CRM + Zgody, walidacja pozytywna i negatywna, `POST /v1/ledger/{id}` `422` → `201`, round-trip `GET /v1/schema` JSON/TS/Zod) oraz zaktualizowany test end-to-end Tutoriala 05 ([`cms_tutorial_tests.blood`](../cms_tutorial_tests.blood)).

---

## ADR-017: Jedna maszyna stanów wydania i pełny cykl życia kampanii

- **Kontekst:** Kampania w CMS ma początek i koniec, bywa przesuwana, odwoływana po starcie i oglądana w całości przed akceptacją. Wejście wydania w życie nie może zależeć od tego, czy ktoś akurat zapisze encję, a dwa równoległe zapisy nie mogą się nadpisać.
- **Decyzja:**
  1. **Tylko [`lifecycle.blood`](../lifecycle.blood) zmienia stan wydania z upływem czasu.** Zapis do encji najpierw rozlicza jej zaległe przejścia (`settle_entity`), a dopiero potem dokłada własną rewizję. Każde przejście to osobna rewizja, zdarzenie audytu i commit.
  2. **`serve` promuje co sekundę.** Odczyt nadal sam dolicza zaległe przejścia, więc jest dokładny także między cyklami.
  3. **Koniec i odwołanie cofają tylko to, co wniosło wydanie.** Pole zmienione później przez kogoś innego zostaje, a przy odwołaniu wraca w `collisions`.
  4. **Czas kampanii zmienia się w jednym miejscu** (`PATCH /v1/campaigns/{cid}`). Zmiana samego czasu nie kasuje akceptacji, bo treść się nie zmieniła.
  5. **Kampania ma wersję (CAS), a `PUT`/`PATCH` zawsze porównuje wersję, którą odczytał**, także bez `If-Match`.
  6. **Łatka wydania jest zapisem intencji redaktora.** Zapis na żywo i przesunięcie wydania nie liczą jej od nowa względem Live, bo wtedy znikałyby pola równe dzisiejszej wartości.
  7. **Wydanie dodaje się jedną drogą:** `POST /v1/entities/{id}/releases`, w kampanii z `campaign_id`. Nie ma osobnego wywołania, które promuje kampanię: robi to zegar serwera.
- **Konsekwencje:**
  - `+` Historia, podróż w czasie i odczyt na żywo pokazują to samo.
  - `−` Wejście wydania podbija wersję encji: `If-Match` pobrany tuż przed startem dostanie `409` i trzeba odczytać ją ponownie. Równoległy zapis bez `If-Match` też może dostać `409`.
  - `−` Kampania `Atomic` zaakceptowana po terminie startuje w chwili ostatniej akceptacji, a nie wstecz.
  - `−` Członkowie kampanii wchodzą osobnymi commitami. Jeśli unikalna wartość w jednym z nich jest już zajęta, to wydanie wraca do redaktora z konfliktem, a pozostałe wchodzą.
  - `−` Odwołanie kampanii, która już działa, wymaga roli `Reviewer` lub `Admin`.

---

## ADR-018: Istnienie encji i czas są częścią rdzenia, znaczenie należy do aplikacji

- **Kontekst:** Aplikacja nad silnikiem planuje nowe encje, wycofuje stare, chce widzieć nadchodzące zmiany w jednym miejscu i pokazywać coś tylko w wybranych godzinach. Każdą z tych potrzeb łatwo rozwiązać osobnym przypadkiem dla strony albo bloku, ale wtedy rdzeń przestaje być rdzeniem.
- **Decyzja:**
  1. **Istnienie encji jest stanem, który zmienia wydanie.** Wydanie może wprowadzić encję, zmienić jej pola albo ją wycofać. Dzięki temu kampanie, akceptacje, podgląd, koniec i odwołanie działają dla wszystkich trzech tak samo.
  2. **Encja zaplanowana nie istnieje dla odczytu na żywo** (`HeadState.Planned`). Odnośnik do niej jest pusty, a odpowiedź z takim odnośnikiem odświeża się, gdy encja wejdzie.
  3. **Zwykłe wydanie nie przywraca wycofanej encji.** Wycofanie jest decyzją, więc cofa je tylko wydanie z całą treścią, `PUT` albo przywrócenie wersji.
  4. **Harmonogram to typ pola, a nie osobny byt.** `TimeRule` działa w każdym polu każdej kolekcji, a wspólny harmonogram jest zwykłą encją. Rdzeń podaje `active` i `changes_at`, nic nie ukrywa.
  5. **Drzewo stron, adresy i przekierowania zostają poza rdzeniem.** Aplikacja buduje je z pól `unique`, odnośników i zdarzeń z `GET /v1/outbox`.
- **Konsekwencje:**
  - `+` Nowy rodzaj treści nie wymaga zmian w silniku.
  - `−` Koniec wydania, które wprowadziło encję, zabiera także poprawki zrobione po jej wejściu.
  - `−` Tabela stref czasowych jest w repozytorium i wymaga odświeżenia, gdy zmienią się przepisy. Dla dat sprzed zmiany przepisów reguła może się pomylić o godzinę.

---

## ADR-019: Jeden moduł zapisu

- **Kontekst:** ADR-011 i ADR-013 opisywały jedną drogę zapisu, ale każda ścieżka HTTP składała ją sama z tych samych kroków. Wystarczyło pominąć jeden krok i powstawał błąd: hotfix przywracał wycofaną encję, klucz idempotencji zapisywał się osobno od zmiany, a import kasował to, co `DELETE` wycofuje.
- **Decyzja:**
  1. **Zapis przez HTTP ma trzy kroki** ([`writes.blood`](../writes.blood)): `open_write` wpuszcza żądanie, handler mówi, co się zmienia, `OpenWrite.commit` zapisuje i odpowiada. Handler nie woła `Storage.commit`.
  2. **Kolejność wejścia jest stała:** tożsamość, prawa, powtórka po `X-Idempotency-Key`, tryb kolekcji, wersja. Zapamiętaną odpowiedź dostaje tylko ktoś, kto nadal ma prawo zapisu.
  3. **Zmiana, indeksy, audyt, zdarzenie i odpowiedź dla klucza idempotencji idą w jednym `Storage.commit`.** Zapis bez zdarzenia, bez audytu albo bez porównania wersji jest odrzucany. Wyjątkiem jest `MutableFast`, gdzie o audycie decyduje `AuditPolicy` kolekcji.
  4. **Nowy stan encji składają tylko funkcje `stage_*`** (`stage_live_write`, `stage_schedule_change`, `stage_withdrawal`, `stage_revoke`, `stage_fast_write`, `stage_ledger_append`, `stage_revision`). Używają ich HTTP, import i zegar.
  5. **Usunięcie w imporcie to wycofanie**, takie samo jak `DELETE`: historia zostaje, encję można przywrócić. Import jest odrzucany, gdy wskazują na nią inne żywe encje, a plan ostrzega o tym wcześniej.
  6. **Hotfix poprawia tylko to, co jest na żywo.** Wycofaną encję przywraca `PUT`, przywrócenie wersji albo wydanie z całą treścią.
- **Konsekwencje:**
  - `+` Nowa ścieżka zapisu dostaje te zasady od razu, a poprawka w jednym miejscu działa wszędzie.
  - `+` Każdy zapis widać w `GET /v1/outbox`, także szkice, rejestr i kampanie.
  - `−` Równoległy zapis `MutableFast` albo tego samego szkicu dostaje `409` zamiast cicho nadpisać cudzą zmianę.
  - `−` Import ma własne zatwierdzenie, bo obejmuje wiele encji i zwraca własny wynik. Korzysta z tych samych funkcji `stage_*`.

---

## ADR-020: Model formalny sprawdza kod, który działa

- **Kontekst:** Model z `ReleaseChain.tla` był porównywany z agregatem `ReleaseChain`, którego nic już nie używało. Prawdziwe wydania szły przez `lifecycle.blood`, więc dowód nie mówił nic o tym, co widzi czytelnik, a błędy znajdowały dopiero przeglądy.
- **Decyzja:**
  1. **Model opisuje to, co widać z zewnątrz** ([`lifecycle_verify_tests.blood`](../lifecycle_verify_tests.blood)): pola jako stos warstw, a nie wartości do cofnięcia, które trzyma silnik. Model i kod dochodzą do wyniku dwiema drogami, więc ten sam błąd nie powstanie w obu.
  2. **Sprawdzanym systemem jest API HTTP nad `Storage`**, w każdym osiągalnym stanie i po każdej akcji, także przed przebiegiem zegara i po nim. Decyzje, które nie mają sensu, API musi odrzucić.
  3. **Każda zasada ma model, w którym jej brakuje.** Sprawdzenie ma go złapać.
  4. **`ReleaseChain` znika razem ze swoimi testami.** Walidatory są w [`validators.blood`](../validators.blood), a łączenie łat w [`patches.blood`](../patches.blood).
- **Co znalazł model od razu:**
  - Zapis dowolnego pola po wejściu wcześniejszego wydania odbierał zgody późniejszemu i to wydanie nie wchodziło.
  - Rozwiązanie konfliktu wydania, które już wygasło, przywracało je do życia.
  - Zatwierdzone wydanie pokazywało, że czeka na podpis, i przyjmowało kolejny.
- **Konsekwencje:**
  - `+` Zmiana zasad wydań zaczyna się od modelu, a rozjazd z kodem zatrzymuje `blood test`.
  - `−` Model obejmuje dwa wydania, jedną nakładkę i do dwóch ręcznych zapisów na ścieżkę. Dłuższe historie sprawdzają próby losowe. Wydania wprowadzające i wycofujące encję mają osobny, mniejszy model (ADR-021).
  - `−` Podgląd pobrany w chwili, gdy coś jest już należne, a zegar jeszcze nie przebiegł, daje przy zgodzie `409`. Trzeba go odświeżyć. Zegar w `serve` działa co sekundę.

---

## ADR-021: Dane są spójne w całym planie, nie tylko w chwili zapisu

- **Kontekst:** Reguły treści sprawdzał tylko zapis. Koniec wydania, cofnięcie albo nakładka mogły potem pokazać dokument, którego nikt by nie zapisał. Zatwierdzone wydanie, które przestało pasować, traciło zatwierdzenie i nie mówiło dlaczego. Rdzeń miał też regułę napisaną pod ceny (`PriceAtMost`).
- **Decyzja:**
  1. **Zapis sprawdza cały plan** ([`consistency.blood`](../consistency.blood)). Plan odtwarzają te same funkcje, które wprowadzają wydania, więc sprawdzane jest to, co naprawdę zobaczy czytelnik.
  2. **Człowiek dostaje problem wtedy, gdy może coś z nim zrobić:** przy zapisie, zgodzie, cofnięciu. Zegar niczego nie blokuje, bo o tej porze nikt nie odpowie, a stara treść nie może zostać na żywo.
  3. **Jeden opis problemu wszędzie:** kiedy, przez co, które pole, jaka reguła i jakie wartości.
  4. **Reguły i surowość są konfiguracją kolekcji.** `ContentRule` składa się z ogólnych warunków, a `ProblemPolicy` mówi, czy wolno zapisać mimo problemu.
  5. **Import nie omija reguł kolekcji.** Profil importu może dodać własne, ale nie może pominąć tych z `collection_validators` i `collection_rules`.
  6. **Ręczna zmiana istnienia encji kończy wydania, które na niej leżały.**
- **Jak to jest sprawdzone:**
  - [`lifecycle_verify_tests.blood`](../lifecycle_verify_tests.blood) przechodzi wszystkie osiągalne stany prawdziwego silnika z trzema regułami (około 2500, z kampanią `Partial` i `Atomic`) i w każdym patrzy, co zobaczy czytelnik teraz i w każdej późniejszej chwili. To samo przeszukanie z akceptowaniem każdego problemu znajduje złamane reguły, więc nie jest puste.
  - [`presence_verify_tests.blood`](../presence_verify_tests.blood) ma osobny model encji, którą wydania tworzą i wycofują, i porównuje go z API w każdym stanie.
- **Co znalazły od razu:**
  - Encja wprowadzona przez wydanie, skasowana ręcznie i zapisana od nowa, znikała razem z nową treścią, gdy kończyło się stare wydanie.
  - Import z profilem bez walidatorów zapisywał treść, której `PATCH` by nie przyjął.
  - Nakładka była sprawdzana z treścią z chwili zapisu, a nie z chwili, w której się zaczyna.
  - Lista wydań pokazywała jako czekające wydanie, które już wygasło, dopóki nie przebiegł zegar.
- **Konsekwencje:**
  - `+` Nowa reguła działa od razu przy zapisie, w planie i na liście problemów.
  - `−` Zapis encji z planem kosztuje odczyt jej wydań i nakładek oraz odtworzenie planu. Encja bez planu nie płaci nic poza tym odczytem.
  - `−` Klient musi obsłużyć `422 inconsistent_plan` także przy cofnięciu i zgodzie.

---

## Uwaga bezpieczeństwa (Blood pre-alpha)

Zgodnie z dokumentacją Blood `0.0.26`, wbudowane `pkg/tls` oraz kryptografia są **nieaudytowane**. W `audit.blood` stosujemy per-strumieniowy łańcuch kryptograficzny `std.crypto.sha256` (FIPS 180-4, bez globalnej blokady `meta:audit_head`). W środowiskach produkcyjnych terminacja TLS, uwierzytelnianie (OIDC/JWT) oraz opcjonalny zewnętrzny podpis/WORM sink (np. S3 Object Lock / KMS) powinny stać na bramce przed silnikiem `bd` (np. Caddy / Envoy / ALB), a sam proces `bd` powinien słuchać na prywatnym interfejsie (`127.0.0.1` / sieć wewnętrzna).
