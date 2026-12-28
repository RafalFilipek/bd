# Koncepcje, mechanizmy i opcje silnika `bd`

Ten dokument tłumaczy krok po kroku **jak działa rdzeń**, jakie ma **opcje konfiguracji** i gdzie w kodzie szukać konkretnych mechanizmów. Każdy z opisanych mechanizmów ma odpowiadający mu **uruchamialny i testowany przykład** w [`examples.blood`](../examples.blood) (`blood run -- examples`).

---

## 1. Model danych: niemutowalne rewizje + warstwy wymiarów

Zamiast kopiować całe dokumenty dla każdego języka, rynku i środowiska (`Staged`/`Online`), silnik składa wynik z **rzadkich delt (sparse patches)** ułożonych w stos warstw.

```mermaid
flowchart TD
    G["Scope: global (rev #3)<br/>headline='Fiber Plans'<br/>row:pro.product=@ref(prod:fiber)<br/>row:pro.badge='Popular'"]
    PL["Scope: PL (rev #4)<br/>row:pro.price=199.00<br/>row:pro.badge=Tombstone"]
    PLPL["Scope: PL/pl-PL (rev #5)<br/>headline='Oferta Polska'"]
    SCH["Scheduled: majowka-2027 (as_of >= 2000)<br/>row:pro.cta='Zgarnij Majowke!'"]
    OV["Overlay / Pin (opcjonalny podglad)<br/>row:pro.badge='HIT LATA (Draft)'"]
    OUT["ResolvedEntity + FieldOrigin<br/>kazde pole zna swoje zrodlo i rev_id"]

    G --> PL --> PLPL --> SCH --> OV --> OUT
```

### Kluczowe prymitywy ([`model.blood`](../model.blood))
- **`Revision`** — niemutowalny commit (Git-style) z `parent: Option<u64>` i mapą zmian `patch: Map<str, Val>`. Edycja **nigdy nie nadpisuje** poprzedniej rewizji — zawsze tworzy nowy `rev_id`.
- **Kluczowane pola komponentów** — duże komponenty (np. **Tabela Ofertowa**) trzymają wiersze pod kluczami typu `row:pro.price`, `row:pro.product`, `row:starter.cta`. Dzięki temu:
  - rynek `PL` może nadpisać tylko jedną cenę,
  - hotfix i kampania mogą zmieniać różne wiersze bez konfliktu,
  - `merge3` wykrywa konflikty z dokładnością do pojedynczej komórki.
- **`Val.Tombstone`** — jawne „usuń odziedziczone pole” w warstwie potomnej (np. ukrycie globalnego badge'a na rynku `PL`).
- **`FieldOrigin`** — przy każdym rozwiązanym polu silnik zwraca `{ scope_key, source_label, rev_id }`. Przyszłe UI od razu wie, czy wartość jest dziedziczona z `global`, nadpisana w `PL`, zaplanowana w kampanii, czy pochodzi z draftu.
- **`Val.Money(decimal.Decimal)`** — dokładny 96-bitowy typ dziesiętny (`pkg/decimal`), bez błędów zaokrągleń `f64`.

> Zobacz przykład: `blood run -- example 01` ([`example_01_layered_offer_table`](../examples.blood)).

---

## 2. Akceptacje, cofnięcia, draft na zaakceptowanej wersji i hotfixy

```mermaid
flowchart LR
    R1["R1 (Live)<br/>headline='Spring'<br/>row:pro.price=199"]
    R2["R2 (Approved, Frozen)<br/>2/2 podpisy<br/>row:pro.price=229"]
    R3["R3 (Draft na R2)<br/>0/2 podpisy<br/>row:pro.badge='HIT'"]
    HF["H1 (Hotfix -> Live)<br/>headline='Spring 2027'"]

    R1 -->|branch release| R2
    R2 -->|branch draft| R3
    R1 -->|fast-track hotfix| HF
    HF -.->|merge3: CLEAN| R2
```

### Zasady bezpieczeństwa ([`engine.blood`](../engine.blood))
1. **Opcjonalność polityk (`ApprovalPolicy`)**:
   - `ApprovalPolicy.open()` (`required_approvals: 0`) — natychmiastowa publikacja bez kolejki akceptacji.
   - `ApprovalPolicy.strict(required, hotfix_required)` — np. `strict(2, 0)` wymaga 2 niezależnych recenzentów do zwykłej publikacji, ale pozwala roli `HotfixPublisher` na szybką ścieżkę.
2. **Atestacje przypięte do `rev_id` (`Attestation.Approve` / `Attestation.Revoke`)**:
   - Akceptacja jest wpisem `append-only` przypiętym do **konkretnego `rev_id`**, a nie flagą `status: "approved"` na dokumencie.
   - Edycja tworzy nowy `rev_id` → poprzednie akceptacje **nigdy nie przechodzą** na zmienioną treść.
   - Cofnięcie (`revoke_rev`) dopisuje zdarzenie `Revoke` → `active_approvals(rev_id)` natychmiast spada i blokuje `publish_live` oraz `schedule_release`.
3. **Draft na zaakceptowanej, niewydanej wersji**:
   - `R2` jest zamrożone (ma 2/2 podpisy i czeka na wydanie). Redaktor otwiera `R3` z `parent = Some(R2)`.
   - `R3` zaczyna z `0` akceptacjami, a edycja `R3` **nie narusza** zamrożonego `R2` — `R2` nadal można wydać.
4. **Hotfix + `merge3` + `publish_live_cas`**:
   - `merge3(base, live_hotfix, pending_release)` porównuje każde pole/wiersz: rozłączne zmiany łączą się jako `MergeOutcome.Clean`, a kolizja na tym samym polu zwraca dokładną listę `FieldConflict`.
   - `publish_live_cas(entity, scope, expected_live, new_rev, role)` używa optymistycznego Compare-And-Swap (`Storage.cas_ref`) — jeśli w międzyczasie wszedł hotfix, nieaktualny publish dostaje `KernelError.CasConflict` (HTTP `409`).

> Zobacz przykład: `blood run -- example 02` ([`example_02_workflow_and_merge`](../examples.blood)).

---

## 3. Podgląd w przyszłości i dowolnej wersji (`ReadContext`)

Każdy odczyt dostaje jawny **`ReadContext`**:

| Pole | Znaczenie | Domyślnie (`Live`) |
| :--- | :--- | :--- |
| `now` | Bieżący czas serwera | aktualny timestamp |
| `as_of` | Czas, na jaki rozwiązujemy stan (przyszłość lub przeszłość!) | `== now` |
| `scope_chain` | Kolejność dziedziczenia wymiarów, np. `["global", "PL", "PL/pl-PL"]` | `["global"]` |
| `overlays` | Nazwane nakładki robocze, np. `["release/q2", "draft/carol"]` | `[]` |
| `pins` | Dokładne przypięcie pojedynczej encji do konkretnej rewizji (`entity_id -> rev_id`) | `{}` |
| `actor_role` | Rola RBAC (`Viewer`, `Editor`, `Reviewer`, `HotfixPublisher`, `Admin`) | `Viewer` |

### Jak to działa z relacjami i cache'em?
- Zaplanowana publikacja to [`ScheduledRef`](../model.blood) (`effective_from`, opcjonalne `effective_until`). Gdy pytasz o `as_of = 2500`, silnik nakłada wszystkie aktywne na tę chwilę publikacje chronologicznie (i zdejmuje te po `effective_until`).
- **Propagacja w głąb grafu:** ten sam `ReadContext` leci do każdej dociąganej relacji w `refs` i w `POST /v1/mget` — jeśli strona/tabela ofertowa linkuje do produktu, któremu 1 maja zmienia się cena, podgląd tabeli na 1 maja automatycznie pokaże nową cenę produktu.
- **Ochrona RBAC i Cache:** każde zapytanie z `as_of != now`, `overlays` lub `pins`:
  - wymaga roli z `Role.can_preview` (`Viewer` dostaje **`403 Forbidden`**),
  - omija zmaterializowaną projekcję `Live`,
  - zawsze zwraca `Cache-Control: private, no-store` (`cacheable: false`).

> Zobacz przykład: `blood run -- example 03` ([`example_03_time_travel_and_pins`](../examples.blood)).

---

## 4. HTTP API: bez pułapki `depth`, z `Cache-Tag` i Materialized Live Read

Zamiast zagnieżdżonego `depth=3` (który duplikuje obiekty i psuje cache), API daje dwa komplementarne wzorce ([`api_http.blood`](../api_http.blood)):

1. **`GET /v1/entities/{id}?scope=...&include=...`** — **Normalized Graph**:
   - Bez `include` zwraca tylko ID referencji (maksymalna kontrola cache).
   - Z `include=row:pro.product,row:featured.product` dociąga relacje **raz** do płaskiej, zdeduplikowanej tablicy `refs` i automatycznie wystawia nagłówek **`Cache-Tag: entity:offer:table,entity:prod:fiber`**.
   - Dla ruchu `Live` trafia w **CQRS-lite Materialized Live Read** (`X-Materialized-Cache: HIT`, ~2.1 µs dla 79 KB Tabeli Ofertowej). Publikacja lub hotfix na *dowolnej* encji z `refs` (np. `prod:fiber`) automatycznie unieważnia zależne snapshoty przez indeks odwrotny `sdep`.
2. **`POST /v1/mget`** — **DataLoader Batch Endpoint**:
   - Pobiera dowolną grupę encji w jednym żądaniu HTTP, deduplikuje powtórzone ID, zgłasza `missing`, propaguje ten sam `ReadContext` i wystawia zbiorczy `Cache-Tag`.
   - Świetnie łączy się z podziałem wg zmienności: wolno zmienne teksty/media bierzesz w `include`, a gorące ceny/stany jednym strzałem w `mget`.

> Zobacz przykład: `blood run -- example 04` ([`example_04_http_refs_mget_and_cache`](../examples.blood)).

---

## 5. Schema-as-Code i 3 generyczne tryby kolekcji

Silnik **nie zna pojęć domenowych** (takich jak „zgoda RODO”, „produkt” czy „tabela ofertowa”). Zamiast tego udostępnia deklaratywny [`SchemaRegistry`](../schema.blood) i 3 generyczne tryby [`CollectionMode`](../schema.blood):

| Tryb | Zapis / Koszt | Co dostajesz | Przykładowe użycie |
| :--- | :--- | :--- | :--- |
| **`Versioned`** | Niemutowalne rewizje + `refs` | Warstwy i18n/rynek, akceptacje, drafty, hotfixy, `merge3`, podgląd w przyszłości | CMS (strony, karuzele, tabele ofertowe), PIM, treści regulaminów |
| **`MutableFast`** | Bezpośredni zapis `O(1)` | Zero narzutu grafu rewizji, nadal walidowane przez schemat | Szybko zmieniające się dane: stany magazynowe, ceny live, liczniki CRM |
| **`AppendOnly`** | Monotoniczny, niemutowalny ledger (`seq`) | Pełna historia zdarzeń + opcjonalne `content_rev_ref` (wskazujące dokładny `rev_id` tekstu!) + szybki odczyt ostatniego stanu | Zarządzanie zgodami (RODO), audyt zmian, strumień zdarzeń CRM |

### Opcje walidacji w `SchemaRegistry`
- `strict_fields: true` — odrzuca literówki (np. `row:pro.pirce`) przed zapisem błędem `SchemaViolation` (HTTP `422`).
- Wzorce wildcard dla dużych komponentów: `row:*.price`, `row:*.product`, `row:*.cta`.
- Typowane referencje `FieldType.Ref { target_collection }` — sprawdzają prefiks kolekcji docelowej i opcjonalnie (przez `CommitCheckOptions.verify_refs_exist`) istnienie celu w bazie.
- Izolacja trybów — próba zapisu `MutableFast` na kolekcji `AppendOnly` zwraca `KernelError.ModeMismatch`.

> Zobacz przykład: `blood run -- example 05` ([`example_05_schema_and_three_modes`](../examples.blood)).

---

## 6. Wymienny `Storage` (efekt w Bloodzie) i gwarancje jakości

Cała logika biznesowa deklaruje wyłącznie `needs { Storage }` ([`storage.blood`](../storage.blood)):
- **`Storage.Memory`** — czysty RAM (`caps: []`), zero I/O, testy w milisekundach.
- **`Storage.Kv(dir)`** — wbudowany, crash-safe silnik **LSM + WAL + Blob** (`pkg/kv`), atomowe `WriteBatch` (zarówno pojedyncze commity, jak i hurtowy `ingest_live_batch`).
- **Gotowość pod korpo:** wąski kontrakt `service Storage` (15 operacji) celowo mapuje się 1:1 na **PostgreSQL** (`pkg/pg` z `COPY IN` + `UPDATE ... WHERE rev = $1`) oraz **MongoDB** (Replica Set + `findOneAndUpdate`).

### Cztery warstwy weryfikacji jakości w repo
1. **Kompilator + Linter (`blood check`, `blood lint`)** — typy linearne (`Mutex<kv.KvDb>`), kontrola `view`, jawne `caps` i wyczerpujące dopasowanie błędów (`0 lint findings`).
2. **Formalny model checking + Conformance (`verify_model_tests.blood` + `chain_verify_tests.blood`)** — `pkg/verify` wyczerpująco sprawdza każdą osiągalną krawędź specyfikacji przeciwko **prawdziwemu `engine.blood`** oraz **prawdziwemu `chain.blood`** (port `ReleaseChain.tla`, `verify.spec.conform`) + 6 mutation gates (`WorkflowModel` + `K2-1` / `K2-3`).
3. **Property-Based Testing (`quality_tests.blood`, `chain_tests.blood`)** — 200 prób `std.Tape` na prawach algebraicznych `merge3` + 150 losowych łańcuchów `ReleaseChain` weryfikujących niezmienniki `K2-1`, `K2-3`, `K2-4.2` i `K3-1`.
4. **Deterministyczny chaos dyskowy (`SimDisk` + `SimFs`)** — wstrzykiwanie `EIO`/`ENOSPC` i nagłej utraty zasilania (`Disk.crash(seed)`) na `Storage.Kv` z weryfikacją odzyskania WAL.

> Zobacz przykład: `blood run -- example 06` ([`example_06_storage_cas_and_batch`](../examples.blood)).

---

## 8. `ReleaseChain` — łańcuch wydań, propagacja w przód i twarde niezmienniki (`K2-1`..`K3-3`)

Pliki: [`chain.blood`](../chain.blood), [`chain_tests.blood`](../chain_tests.blood), [`chain_verify_tests.blood`](../chain_verify_tests.blood)

Dla elementów z harmonogramem wielu przyszłych zmian jednocześnie (np. *Poniedziałek → Black Weekend → Święta* + równoległe hotfixy) wprowadzamy agregat `ReleaseChain` (zaadaptowany i rozbudowany z architektury `uber-cms`):

```mermaid
flowchart LR
    T0["Timeline (immutable past)\nInitial / Release / Hotfix / Rollback / Withdrawn"]
    P1["ReleaseItem P1 (t=200)\nbased_on -> candidate\narmed_live (zamrożony po akceptacji)"]
    P2["ReleaseItem P2 (t=400)\nbased_on -> candidate\narmed_live"]
    OV["TimeOverlay (t=300..400)\nrzadka delta (K2-3)"]

    T0 -- "merge3 propagacja\n(K2-2: zgody zachowane)" --> P1
    P1 -- "K2-1 bramka:\nnieuzbrojony P1 blokuje P2" --> P2
    T0 -. "resolve_armed(at) + next_transition (K3-1)" .-> OV
```

Najważniejsze niezmienniki wymuszane przez jądro i formalnie dowiedzione przez `pkg/verify`:

| Niezmiennik | Mechanizm w [`chain.blood`](../chain.blood) |
| :--- | :--- |
| **`K2-1` (Bramka łańcucha)** | `advance_clock` i `resolve_armed` zatrzymują się na pierwszym przeterminowanym, ale nieuzbrojonym lub skonfliktowanym elemencie — niezaakceptowana treść nigdy nie prześlizgnie się bokiem przez późniejsze wydanie `P2`. |
| **`K2-2` (Akceptacja na delcie)** | `RuleApproval` wiąże `delta_hash` (`based_on -> candidate`) i `config_hash`, a nie `base_hash`. Czysta propagacja hotfixa z innego pola zachowuje ważne akceptacje bez ponownego obiegu. |
| **`K2-3` (Nakładki jako delty)** | `TimeOverlay` jest rzadką łatą (`patch`), nakładaną w kolejności `priority` w oknie `[from_ts, to_ts)`. Nigdy nie nadpisuje hotfixów spoza swojego zbioru pól. |
| **`K2-4` / `K2-4.2` / `K3-3` (Revoke po wejściu i niemutowalna przeszłość)** | `revoke` przed wejściem rozbraja (`Disarmed`); `revoke` po wejściu dopisuje **chirurgiczny `Rollback`** cofający wyłącznie niezmienione później pola (zachowując późniejsze hotfixy). Odczyty dla `t < now` nigdy nie ulegają zmianie — nawet po spóźnionej akceptacji (`armed_at`). |
| **`K2-5` (Wycofanie `Withdrawn`)** | Jeśli chirurgiczny rollback narusza `ContentValidator` (np. `promo_price > base_price`), agregat przechodzi w stan `Withdrawn` (wygrywa nad nakładkami; referencje renderują się jako `null`). Przywrócenie hotfixem wymaga braku reguł akceptacji, inaczej zwraca `RestoreNeedsApproval`. |
| **`K3-1` (Przełączanie zegarem bez crona)** | `resolve_armed(at)` zwraca stan oraz dokładny znacznik `next_transition: Option<u64>` do wyznaczenia `Cache-Control: max-age`. |

---

## 9. Deklaratywne reguły akceptacji, `PreviewToken`, walidatory i idempotentność (`CommandRunner`)

Pliki: [`rules.blood`](../rules.blood), [`command.blood`](../command.blood), [`chain.blood`](../chain.blood)

- **Reguły akceptacji napędzane danymi (`ApprovalRule`):** zero reguł pasujących do delty = zero wymaganych zgód. Selektor wspiera `types`, `elements`, `tags` oraz wzorce ścieżek z wildcardem (`seo.*`, `row:*.price`). Warunki: `Changed`, `PctChange` (`Up`/`Down`/`Any` na dokładnym `decimal.Decimal`), `AfterEquals`, `All`, `Any`.
- **Kanoniczny `PreviewToken` (`pt1:...`):** jedna funkcja `compute_preview_token` wiąże `item_id`, `delta_hash`, `base_hash`, `epoch` oraz `config_hash` wszystkich aktywnych reguł. Powrót treści `A -> B -> A` na tej samej bazie i epoce daje ten sam token; zmiana bazy, epoki lub reguł unieważnia nieaktualne okna UI (`ApprovalRejected` / `StaleToken`). Wywołanie `ReleaseChain.approve` używa typowanego `ApprovalRequest` (brak ryzyka zamiany argumentów `str`).
- **Deklaratywne walidatory treści (`ContentValidator`):** `RequiredField`, `RequiredIf`, `TextMinLen`, `TextMaxLen`, `NonNegativeMoney`, `PriceAtMost` (cross-field), `IntRange`, `AllowedValues`. Walidacja uruchamia się na każdym zapisie **oraz atomowo na wszystkich downstreamowych wydaniach po propagacji** — odrzucona propagacja nie zostawia żadnego częściowego zapisu.
- **Obowiązkowa idempotentność komend (`CommandRunner`):** wymaga `idempotency_key` i `request_hash`, powtarza ten sam wynik przy retry, zgłasza `IdempotencyConflict` dla innego payloadu pod tym samym kluczem, a przy błędzie nie zostawia żadnego śladu w cache ani audycie (właściwość `P1b`).

> Zobacz przykład: `blood run -- example 07` ([`example_07_release_chain_and_rules`](../examples.blood)).

---

## 10. Bajtowe szkielety JSON (`JsonSkeleton`) i `GET /v1/rendered/{id}`

Pliki: [`skeleton.blood`](../skeleton.blood), [`api_http.blood`](../api_http.blood), [`bench.blood`](../bench.blood)

Dla stron składających się z wielu kart/ofert (np. strona z 30 ofertami) pełne `JSON.parse` + obiektowy populate + `JSON.stringify` na ścieżce odczytu nie jest potrzebne:

1. Zapis lub pierwsza materializacja tnie JSON dokumentu nadrzędnego na niezmienne kawałki bajtowe `parts: Vec<Vec<u8>>` i listę slotów referencji `refs: Vec<str>`.
2. Liście (`prod:*`, `offer:*`) trzymają gotowe bajty JSON (`materialize_leaf_bytes`).
3. Na odczycie `stitch_skeleton` kopiuje naprzemiennie surowe bajty szkieletu i bajty liści do jednego bufora `std.bytes.Bytes` (**zero parsowania, zero serializacji JSON**; brakująca lub wycofana referencja wstrzykuje `null` zgodnie z `K2-5`).
4. Endpoint **`GET /v1/rendered/{id}`** wystawia gotowy zszyty JSON z `Cache-Tag` dla wszystkich użytych encji oraz obsługą podglądu przyszłości `as_of` (RBAC + `Cache-Control: private, no-store`).

W benchmarku `-O3` na stronie z **30 ofertami** bajtowe zszywanie szkieletu osiąga **`364–394 ns` mediany** (~**2,5–2,7 mln stron/s na 1 rdzeń**, **~180× szybciej** niż naiwny populate przy `1.7 MiB` RSS).

> Zobacz przykład: `blood run -- example 08` ([`example_08_json_skeleton_rendering`](../examples.blood)).

---

## 11. Headless Batch / ImpEx Engine (TSV + Skrypt arkuszowy → jeden IR i HTTP API dla UI)

Pliki: [`batch_model.blood`](../batch_model.blood), [`batch_table.blood`](../batch_table.blood), [`batch_script.blood`](../batch_script.blood), [`batch_engine.blood`](../batch_engine.blood), [`batch_tests.blood`](../batch_tests.blood)

Silnik wsadowy (zaadaptowany z `bloodpex` i rozbudowany w Blood `0.0.25` jako czysto headlessowy moduł nad jądrem `bd`) obsługuje dwa wejścia kompilowane do jednego wspólnego IR (`BatchProgram`):

1. **Tabele TSV (wklejane z Excela / pod UI redaktorskie):**
   - Nagłówek nazwy zmiany (`Zmiana\tZGL-1024 ...`), tryby `zmień`, `dodaj lub zmień`, `zastąp`, `usuń`.
   - Pusta komórka = bez zmian, `(wyczyść)` = `Val.Tombstone`.
   - **Wiersz domyślny (`*`)** uzupełniający puste komórki w tabeli, **formuły w komórkach** (`= -15%`, `= @love-24 + 20`), **inline schodki cenowe** (`1-6: 30; 7-24: 85`) lub osobna podtabela `Oferty › Ceny` z walidacją nienachodzących okresów (zapisywane po **stabilnym kluczu biznesowym** `price:1-6.amount`, a nie po indeksie tablicy!), oraz kolumna **`Pozycja`** (`początek`, `koniec`, `przed:<kod>`, `po:<kod>`).
2. **Skrypt arkuszowy dla power-userów (`batch_script.blood`):**
   - Kolejność bloków i linii nie zmienia wyniku (udowodnione przez **150-próbowy PBT permutacji** w [`batch_tests.blood`](../batch_tests.blood)).
   - `$makro`, `id1, id2`, `+nowy like stary` (z ostrzeżeniem, gdy nietknięty tekst po `like` nadal zawiera starą wartość zmienionego pola!), `-usuń` (wykonywane na końcu, więc `+nowa like stara` + `-stara` działa jako zmiana kodu), `* if umowa = 24 and cena > 90`, `{interpolacja}`, `@inna.cena - 10%` na dokładnym `decimal.Decimal`, wbudowana mini-tabela `id | cena | haslo`.
   - Wykrywanie cykli zależności, konfliktów równorzędnych zapisów (z numerami obu linii) oraz ostrzeżenia o nie-idempotentnych formułach (`cena = cena - 10%`).
3. **Pełne wpięcie w jądro `bd` i HTTP API dla UI (`api_http.blood`):**
   - `POST /v1/batch/plan?format=tsv|script&scope=...` → zwraca strukturalny JSON `BatchPlanDto` („było → będzie”, wszystkie błędy komórek naraz po polsku z podpowiedziami Levenshteina, ostrzeżenia, wymagane role z `ApprovalRule`, `PreviewToken` i `plan_hash`), nic nie zapisując.
   - `POST /v1/batch/apply?format=tsv|script&scope=...` (`X-Idempotency-Key`, opcjonalny `X-Expected-Plan-Hash`) → weryfikuje `seen_hash` (ochrona przed nadpisaniem cudzej zmiany → `409 StaleToken`), sprawdza `SchemaRegistry` (w tym istnienie kodów `FieldType.Ref` w katalogu) i `ContentValidator`, zapisuje wszystko atomowo jednym `Storage.put_batch` i bezpiecznie odtwarza wynik przy retry (`replayed: true`).

W benchmarku `-O3` pełne sparsowanie i zaplanowanie 200 ofert TSV (z wierszem `*`, formułami i inline schodkami) zajmuje **`2.50 ms`** (~**80 tys. ofert/s**, `4.0 MiB` RSS).

> Zobacz przykład: `blood run -- example 09` ([`example_09_batch_tsv_and_script`](../examples.blood)).


