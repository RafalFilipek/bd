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
   - Dla ruchu `Live` trafia w **CQRS-lite Materialized Live Read** (`X-Materialized-Cache: HIT`, ~2.27 µs w `Storage.Memory` / 8 alokacji w `Storage.Kv` dla 79 KB Tabeli Ofertowej). Snapshot trzyma granicę ważności `valid_until` (dynamiczny `Cache-Control: max-age`), a zapis chroni monotoniczna epoka `publish_epoch` (brak wyścigu TOCTOU). Publikacja, cofnięcie lub zaplanowanie na *dowolnej* encji z `refs` (np. `prod:fiber`) automatycznie unieważnia zależne snapshoty przez indeksy `sdep` + `sfwd`.
2. **`POST /v1/mget`** — **DataLoader Batch Endpoint**:
   - Pobiera grupę encji w jednym żądaniu HTTP (z twardymi limitami DoS: max 500 ID, 16 scope'ów, 64 include/pins), deduplikuje powtórzone ID, zgłasza `missing`, propaguje autorytatywny `ReadContext` serwera (parametr `?now=` od klienta jest ignorowany!) i zawsze zwraca `Cache-Control: private, no-store` oraz zbiorczy `Cache-Tag`.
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

### Kompozytowy Schema-as-Code (Single Source of Truth dla CMS, PIM, CRM, Zgód)
Każdy zapis przechodzi przez silnie typowany [`SchemaRegistry`](../schema.blood) zanim trafi do `Storage` (HTTP **`422 SchemaViolation`** przy dowolnym naruszeniu):
- **Typy prymitywne i ograniczone:** `Text { min_len, max_len }` (znaki UTF-8), `Int { min, max }`, `Money { allow_negative }` (`decimal.Decimal`), `Bool`, typowane `Ref { target_collection }` (weryfikacja prefiksu + opcjonalnie istnienia celu w `Storage`), zamknięty **`Enum { values }`** oraz **`StringList { delimiter, min_items, max_items }`** (bez pustych elementów).
- **`TimeRule`** — kiedy coś działa: `from`, `until` i godziny tygodnia (`weekly`) w strefie `time_zone`. Opis w sekcji 13.
- **`RichText`** — drzewo z węzłami `text`, `link`, `ref_link` (odnośnik do encji) i `ref_value` (wartość jednego pola innej encji, np. numer telefonu). `ref_value` podaje `ref_id` i `field`, a klient bierze wartość z `refs`. Pole musi być zadeklarowane i mieć jedną wartość: tekst, liczbę, kwotę, `Bool`, `Enum` lub `DateTime`. Pola bloków odpadają, bo blok można usunąć. Encja z taką wartością liczy się w `used-by` i w cache jak przy każdym innym odnośniku.
- **Struktury kompozytowe (zachowujące rzadkie nakładki, `merge3` i wildcard `ApprovalRule`!):**
  - **`GroupSchema`** — typowane zagnieżdżone obiekty (`seo.title`, `seo.noindex`, `contact.email`) z własnym `required` i `strict_fields`.
  - **`KeyedMapSchema`** — typowane mapy/tabele kluczowane (`tier:retail.price`, `row:pro.price`) z per-wierszową walidacją wymaganych pól i `strict_fields`.
  - **`BlockGroupSchema` + `BlockSchema`** — **dyskryminowane unie bloków w stylu PayloadCMS** (`comp:hero.type = "banner"`, `comp:offer_pro.type = "offer"`, kolejność w `order_field`, np. `components_order`): wymuszają poprawny `block_type`, wymagane pola danego wariantu, odrzucają obce pola między wariantami (`comp:hero.price` na banerze → `422`) oraz sprawdzają integralność `order_field` (zero wiszących lub zduplikowanych ID).
- **Izolacja trybów i automatyczny Batch:** próba zapisu `MutableFast` na kolekcji `AppendOnly` zwraca `KernelError.ModeMismatch`, a `BatchDictionary.register_schema_fields(col)` wyprowadza typowane kolumny wsadowe bezpośrednio z `CollectionSchema`.
- **Introspekcja JSON + Codegen TypeScript i Zod (`GET /v1/schema`, [`typegen.blood`](../typegen.blood)):**
  - `GET /v1/schema` (lub `?format=json`) — bezstratny `SchemaIntrospectionDto` (gotowy pod generator **OpenAPI 3.1**),
  - `GET /v1/schema?format=ts` — gotowy plik **`bd-types.ts`** (`MoneyString`, `EntityRef<"product">`, interfejsy grup/map, dyskryminowane unie `*Block`, `BdCollections`),
  - `GET /v1/schema?format=zod` — gotowe walidatory runtime **`bd-schemas.ts`** (`z.discriminatedUnion("type", [...])`, `z.enum([...])`, `z.record(...)`, `.strict()`, `z.infer`, `BdSchemas`) pod formularze frontendowe i BFF.

> Zobacz przykład: `blood run -- example 05` ([`example_05_schema_and_three_modes`](../examples.blood)) oraz testy wielodomenowe w [`typegen_tests.blood`](../typegen_tests.blood).

---

## 6. Wymienny `Storage` (efekt w Bloodzie) i gwarancje jakości

Cała logika biznesowa deklaruje wyłącznie `needs { Storage }` ([`storage.blood`](../storage.blood)):
- **`Storage.Memory`** — czysty RAM (`caps: []`) z indeksami `O(1)`, zero I/O, testy w milisekundach.
- **`Storage.Kv(dir)`** — wbudowany, crash-safe silnik **LSM + WAL + Blob** (`pkg/kv`), jedna atomowa transakcja `commit_batch` (CAS + rewizje + refy/usunięcia + inwalidacja snapshotów + trwały `IdempotencyRecord` w jednym `WriteBatch`) i surowe ramkowanie snapshotów (bez podwójnego parsowania JSON).
- **Gotowość pod korpo:** wąski kontrakt `service Storage` (30 operacji) mapuje się bezpośrednio na **PostgreSQL** (`pkg/pg` z transakcją SQL + `UPDATE ... WHERE rev = $1`) oraz **MongoDB** (Replica Set + transakcje wielodokumentowe / `findOneAndUpdate`).

### Cztery warstwy weryfikacji jakości w repo
1. **Kompilator + Linter (`blood check`, `blood lint`)** — typy linearne (`Mutex<kv.KvDb>`), kontrola `view`, jawne `caps` i wyczerpujące dopasowanie błędów (`0 lint findings`).
2. **Model formalny ([`lifecycle_verify_tests.blood`](../lifecycle_verify_tests.blood))** — `pkg/verify` sprawdza zasady cyklu życia wydania w każdym osiągalnym stanie modelu, a potem po każdej akcji porównuje model z **prawdziwym API HTTP**. Pięć modeli z usuniętą jedną zasadą pilnuje, że sprawdzenie naprawdę coś łapie.
3. **Property-Based Testing (`quality_tests.blood`, `lifecycle_verify_tests.blood`, `batch_tests.blood`)** — 500 prób `std.Tape`: prawa algebraiczne `merge3`, 150 losowych historii jednej encji z wieloma wydaniami i nakładkami oraz 150 losowych permutacji skryptów wsadowych (z `* if` i `ClearPrefix`).
4. **Deterministyczny chaos dyskowy (`SimDisk` + `SimFs`)** — wstrzykiwanie `EIO`/`ENOSPC` i nagłej utraty zasilania (`Disk.crash(seed)`) na `Storage.Kv`, w tym atomowy `commit_batch` (utworzenia + edycje + usunięcia + trwały rekord idempotentności + inwalidacja snapshotów) oraz testy bezpieczeństwa `Storage.Kv` (wstrzykiwanie separatorów, fail-closed na uszkodzonej atestacji, wygasanie `valid_until`).

> Zobacz przykład: `blood run -- example 06` ([`example_06_storage_cas_and_batch`](../examples.blood)).

---

## 7. Wydania w czasie i ich niezmienniki (`K2-1`..`K3-3`)

Pliki: [`lifecycle.blood`](../lifecycle.blood), [`temporal.blood`](../temporal.blood), [`lifecycle_verify_tests.blood`](../lifecycle_verify_tests.blood)

Na jednej encji może czekać wiele zmian naraz (*Poniedziałek → Black Weekend → Święta* i pilne poprawki obok). Każde wydanie to osobna, rzadka łata z własnym terminem i własnymi zgodami. Pola encji można sobie wyobrazić jako stos: na dole to, co ktoś zapisał ręcznie, wyżej po jednej warstwie na każde żywe wydanie. Wydanie kładzie swoje warstwy, gdy wchodzi, i zabiera tylko swoje, gdy się kończy.

| Niezmiennik | Co to znaczy |
| :--- | :--- |
| **`K2-1` (bramka)** | Wchodzi tylko wydanie z kompletem zgód i bez konfliktu. Wydania nie czekają na siebie nawzajem: późniejsze wejdzie także wtedy, gdy wcześniejsze nie ma zgody, i nie wniesie jego treści, bo zawiera tylko własne pola. Wspólny start daje kampania `Atomic`. |
| **`K2-2` (poprawka obok wydania)** | Zapis innych pól nie rusza zatwierdzonego wydania, także gdy w międzyczasie weszło wcześniejsze. Zapis pola, które wydanie ustawia, daje konflikt: redaktor decyduje, co ma być, i zgody zbiera się od nowa. Nowych zgód wymaga też zmiana samych reguł. |
| **`K2-3` (nakładka)** | Nakładka zakrywa pola tylko w swoim oknie `[from_ts, to_ts)`. Zapis zrobiony pod nią trafia do treści, a wartość z nakładki nie. |
| **`K2-4` / `K3-3` (koniec i cofnięcie)** | Znikają tylko wartości tego wydania. Poprawka zrobiona ręcznie i treść późniejszego wydania zostają. |
| **`K2-4.2` (przeszłość)** | Odczyt przeszłej chwili nigdy się nie zmienia. Wydanie zatwierdzone po terminie wchodzi w chwili zgody, nie wstecz. |
| **`K3-1` (zegar)** | Odczyt pokazuje to samo przed przebiegiem zegara i po nim, a `next_transition` mówi, do kiedy odpowiedź jest ważna. |
| **`K2-5` (ręka wygrywa)** | Ręczne wycofanie encji albo jej ręczny powrót kończy wydania, które na niej leżały. Ich koniec nie przywróci skasowanej treści ani nie ruszy nowej. |

### Spójność w całym planie

Plik: [`consistency.blood`](../consistency.blood), testy: [`consistency_tests.blood`](../consistency_tests.blood)

Treść zmienia się także wtedy, gdy nikt nie siedzi przy ekranie: wydania i nakładki zaczynają się i kończą. Dlatego każdy zapis encji, która ma coś zaplanowane, odtwarza jej plan do końca i sprawdza schemat oraz walidatory w każdej chwili, w której treść się zmieni. Silnik nie wie, czego dotyczą reguły: może to być cena, liczba miejsc albo wymagany link.

1. **Zapis nie może dodać nowego problemu.** Problemy, które już były, go nie blokują, więc zepsutą treść da się poprawiać krok po kroku.
2. **Czekające wydanie, które przestało pasować, zostaje wstrzymane.** Zapis przechodzi i wymienia je w nagłówku `X-Held-Releases`, a w `GET /v1/outbox` pojawia się `release.held`. Zapis, który usunie przyczynę, zatwierdza je z powrotem bez nowych zgód. Jeśli jego termin w tym czasie minął, nie wejdzie samo z opóźnieniem: trzeba mu podać nową datę.
3. **Każdy inny problem wraca do osoby, która zapisuje,** jako `422 inconsistent_plan`. Dotyczy to końca działającego wydania, cofnięcia, zgody i nakładki.

```json
{
  "error": "inconsistent_plan",
  "message": "'event:a' would break a rule at 300, release_end of 'big': booked: 80 booked, but only 50 seats: raise seats or lower booked",
  "problems": [{
    "entity_id": "event:a", "scope_key": "global", "at": 300,
    "causes": [{ "kind": "release_end", "id": "big" }],
    "path": "booked", "code": "validator_failed",
    "message": "80 booked, but only 50 seats: raise seats or lower booked",
    "params": [{ "key": "rule", "value": "booked_within_seats" }, { "key": "field:booked", "value": "80" }, { "key": "field:seats", "value": "50" }]
  }],
  "accept": "ap1:…"
}
```

`at` mówi kiedy, `causes` przez co, `path` i `params` co poprawić. `until` pojawia się, gdy późniejsza zaplanowana zmiana sama usuwa problem.

O tym, czy można zapisać mimo problemu, decyduje kolekcja: `cfg.set_problem_policy("event", ProblemPolicy.Refuse)` nie pozwala nigdy, a domyślne `Confirm` pozwala powtórzyć zapis z nagłówkiem `X-Accept-Problems` i kodem z `accept`. Kod pasuje tylko do tych problemów, które ktoś widział. Zgoda trafia do audytu.

**Koniec wydania nigdy nie jest blokowany**, bo stara treść zostałaby na żywo. Zaakceptowane problemy, a także treść, która przestała pasować po zmianie reguł, pokazują `GET /v1/problems?collection=...`, lista wydań i podgląd wydania. Lista wydań mówi też w `waits_for`, na co czeka każde z nich.

Ograniczenia: plan wsadowy (`POST /v1/batch/plan`) sprawdza tylko stan po zapisie, a późniejsze chwile dopiero `apply`. Zmiana w scopie nadrzędnym nie sprawdza podrzędnych, a scope podrzędny jest sprawdzany razem z odziedziczoną treścią tylko przy `?scope_chain=`, według jej stanu z chwili zapisu. Dla kampanii `Atomic` plan jest liczony dwa razy: gdy wchodzi w terminie i gdy nie wchodzi wcale.

---

## 8. Deklaratywne reguły akceptacji, `PreviewToken`, walidatory i idempotentność

Pliki: [`rules.blood`](../rules.blood), [`validators.blood`](../validators.blood), [`temporal.blood`](../temporal.blood)

- **Reguły akceptacji napędzane danymi (`ApprovalRule`):** zero reguł pasujących do delty = zero wymaganych zgód. Selektor wspiera `types`, `elements`, `tags` oraz wzorce ścieżek z wieloma wildcardami (`seo.*`, `row:*.price`). Warunki: `Changed`, dokładny `PctChange` (arytmetyka krzyżowa na `decimal.Decimal` bez zaokrągleń, ścisłe kierunki `Up`/`Down`/`Any`, fail-closed przy przepełnieniu), `AfterEquals`, `All` (`All([]) == false`), `Any`.
- **Kanoniczny `PreviewToken` (`pt1:...`):** jedna funkcja `compute_preview_token` (z prefiksowaniem długości pól — brak kolizji sklejania!) wiąże `item_id`, `delta_hash`, `base_hash`, `epoch` oraz pełny `config_hash` wszystkich reguł i walidatorów. Zmiana wydania, bazy albo reguł unieważnia otwarty podgląd (`StaleToken`).
- **Deklaratywne walidatory treści (`ContentValidator`):** `RequiredField`, `RequiredIf`, `TextMinLen` / `TextMaxLen` (liczone po znakach UTF-8), `NonNegativeMoney`, `IntRange`, `AllowedValues` oraz ogólna `Rule`. Działają przy każdym zapisie i w każdej zaplanowanej chwili (sekcja 7).
- **Własna reguła (`ContentRule`):** `when` mówi, kiedy obowiązuje, `must`, co ma być prawdą, a `field`, które pole pokazać redaktorowi. Warunki to `Present`, `Equals`, `Compare` (pole z polem albo z wartością, także daty i kwoty), `All`, `Any` i `Not`. W `message` można wstawić wartości pól: `{booked} booked, but only {seats} seats`. Porównanie pomija brakujące pole, bo o wymagalności mówi schemat.
- **Obowiązkowa idempotentność (`Storage.get_idempotency` + `Storage.commit`):** wymaga niepustego `idempotency_key` oraz `request_hash`, zgłasza `IdempotencyConflict` dla innego payloadu pod tym samym kluczem, a przy błędzie nie zostawia żadnego śladu (`P1b`). Dla zapisów wsadowych rekord idempotentności zapisuje się **trwale i atomowo** w tej samej transakcji `Storage.commit`.

> Zobacz przykład: `blood run -- example 07` ([`example_releases.blood`](../example_releases.blood)).

---

## 9. Renderowanie grafu (`GET /v1/rendered/{id}`) i odseparowany `service ReadCache`

Pliki: [`read_cache.blood`](../read_cache.blood), [`projection.blood`](../projection.blood), [`api_http.blood`](../api_http.blood), [`bench.blood`](../bench.blood)

Dla stron składających się z wielu kart/ofert (np. strona z 30 ofertami) pełne `JSON.parse` + obiektowy populate + `JSON.stringify` na ścieżce odczytu nie jest potrzebne:

1. Pierwsza materializacja tnie JSON dokumentu nadrzędnego na niezmienne kawałki bajtowe `parts: Vec<Vec<u8>>` i listę slotów referencji `refs: Vec<str>` z pełnym escapowaniem RFC 8259 (`0x00..0x1F`), pomijaniem `Val.Tombstone` i cytowaniem `Val.Money` jako string JSON (zero utraty precyzji w JS!).
2. Liście (`prod:*`, `offer:*`) trzymają gotowe bajty JSON (`materialize_leaf_bytes`), a `render_entity_stitched` obsługuje zagnieżdżone referencje do głębokości 4 z twardą ochroną przed cyklami (`{"$ref":"..."}`) i **keszuje zszyty wynik jako `LiveSnapshot` w `Storage`** (`skel|...`, `valid_until`, `expected_epoch`, odwrotna inwalidacja `sdep`).
3. Endpoint **`GET /v1/rendered/{id}`** wystawia gotowy zszyty JSON z `Cache-Tag`, `X-Materialized-Cache: MISS/HIT`, obsługą `pin=` oraz podglądu przyszłości `as_of` (RBAC + `Cache-Control: private, no-store`).

W uczciwym benchmarku `-O3` (wywołującym pełne `render_entity_stitched` z `Storage.Memory`) na stronie z **30 ofertami** zszyty snapshot osiąga **`472.9 ns` mediany** (~**2,1 mln stron/s na 1 rdzeń**, **138× szybciej** niż `65.27 µs` dla naiwnego populate przy `1.8 MiB` RSS).

> Zobacz przykład: `blood run -- example 08` ([`example_08_json_skeleton_rendering`](../examples.blood)).

---

## 10. Headless Batch / ImpEx Engine (TSV + Skrypt arkuszowy → jeden IR i zunifikowane governance)

Pliki: [`batch_model.blood`](../batch_model.blood), [`batch_table.blood`](../batch_table.blood), [`batch_script.blood`](../batch_script.blood), [`batch_engine.blood`](../batch_engine.blood), [`batch_tests.blood`](../batch_tests.blood)

Silnik wsadowy (zaadaptowany z `bloodpex` i rozbudowany w Blood `0.0.25` jako czysto headlessowy moduł nad jądrem `bd`) obsługuje dwa wejścia kompilowane do jednego wspólnego IR (`BatchProgram`):

1. **Tabele TSV (wklejane z Excela / pod UI redaktorskie):**
   - Nagłówek nazwy zmiany (`Zmiana\tZGL-1024 ...`), tryby `zmień`, `dodaj lub zmień`, `zastąp` (wyłącznie na podtabelach!), `usuń`, ścisła walidacja nazw list, duplikatów kolumn i niedomkniętych cudzysłowów.
   - Pusta komórka = bez zmian, `(wyczyść)` = `Val.Tombstone`.
   - **Wiersz domyślny (`*`)** uzupełniający puste komórki w tabeli, **formuły w komórkach** (`= -15%`, `= @love-24 + 20`), **generyczne serie przedziałów (`RangeSeriesSpec`)** — zarówno w zapisie skróconym (`0-50: 15; 51-200: 29` lub `1-6: 30; 7-24: 85`), jak i jako osobna podtabela (np. `Strefy › Stawki` w logistyce czy `Oferty › Ceny` w demie telekomowym) z dowolnym prefiksem klucza (`rate:`, `price:`), typem wartości (`Money`/`Int`/`Bool`/`Text`) i walidacją nienachodzących przedziałów także wobec danych już zapisanych w `Storage`, oraz kolumna **`Pozycja`** (`początek`, `koniec`, `przed:<kod>`, `po:<kod>` z wykrywaniem duplikatów i cykli).
2. **Skrypt arkuszowy dla power-userów (`batch_script.blood`):**
   - Kolejność bloków i linii nie zmienia wyniku (udowodnione przez **150-próbowy PBT permutacji** z `* if` i `ClearPrefix` w [`batch_tests.blood`](../batch_tests.blood)).
   - Zagnieżdżone `$makro` (z detekcją cykli), `id1, id2`, wielopoziomowe `+nowy like stary` (rozwiązywane topologicznie), `-usuń`, deterministyczny solver fixpoint `* if ...`, `{interpolacja}` (z obsługą `{{`/`}}`), `@inna.pole - 10%` na dokładnym `decimal.Decimal` oraz arytmetyka dla dowolnych pól kluczowanych (`<ns>:<klucz>.<podpole>`, np. `rate:0-50.cost = rate:0-50.cost + 3`), `- <seria>` (`ClearPrefix`), wbudowana mini-tabela `id | pole1 | pole2`.
   - Izolacja prefiksu kolekcji (`offer:` nie widzi `prod:`, `zone:` nie widzi `offer:`), 6-poziomowe pierwszeństwo zapisów, wykrywanie cykli, konfliktów równorzędnych (niezależnie od kolejności linii) oraz literówek w nazwach pól (Levenshtein po znakach UTF-8).
3. **Zero domeny w rdzeniu (`BatchProfile` + `BatchRegistry`) i atomowy zapis (`api_http.blood` + `batch_engine.blood`):**
   - Rdzeń (`batch_*.blood`, `api_http.blood`) **nie zawiera ani jednej zahardkodowanej domeny** (domyślne `BdApi(ApiConfig.dev())` ma pusty `BatchRegistry` i zwraca `404`). Aplikacja wstrzykuje własne profile domenowe (`BatchProfile`: słownik + `RangeSeriesSpec` + `SchemaRegistry` + `ContentValidator` + `ApprovalRule`) przez `BdApi(cfg)` (`ApiConfig`) i wybiera je parametrem `?collection=<nazwa>` (np. `collection=shipping_zones` lub przykładowe `collection=offers` z [`examples.blood`](../examples.blood)).
   - `POST /v1/batch/plan?format=tsv|script&scope=...&collection=...` → zwraca strukturalny JSON `BatchPlanDto` („było → będzie”, wszystkie błędy komórek naraz po polsku, ostrzeżenia, wymagane role z `ApprovalRule`, `PreviewToken` i `plan_hash`), nic nie zapisując.
   - `POST /v1/batch/apply?format=tsv|script&scope=...&collection=...` (wymagany jawny `X-Idempotency-Key`, opcjonalny `X-Expected-Plan-Hash`) → sprawdza trwały `Storage.get_idempotency` (odporny na restarty i `Storage.Kv`!), egzekwuje **ten sam** `SchemaRegistry`, `ContentValidator`, `ApprovalRule` i `ApprovalPolicy` co reszta jądra, weryfikuje CAS dla wszystkich zmienianych i odczytywanych (`@other`/`like`) encji, i zapisuje wszystko atomowo w **jednym `Storage.commit_batch`** (rewizje + refy + usunięcia + inwalidacja snapshotów + rekord idempotentności + zarchiwizowany surowy plik + `AuditEvent`).

W benchmarkach `-O3`:
- Edycja **1 oferty w katalogu 1 000 ofert** (leniwe ładowanie `O(1)`): **`11.10 µs`** mediany (~**90 tys. planów/s**).
- Pełne sparsowanie i zaplanowanie **200 ofert TSV z pełnym governance** (`Schema` + `Validators` + `ApprovalRules` + `*` + formuły + schodki): **`2.80 ms`** (~**71 tys. ofert/s**, `5.6 MiB` RSS).

> Zobacz przykład: `blood run -- example 09` ([`example_09_batch_tsv_and_script`](../examples.blood)).

---

## 11. Audytowalność Enterprise, Podwójna Tożsamość (`actor` + `on_behalf_of`) i Łańcuch Hashy

Pliki: [`audit.blood`](../audit.blood), [`audit_tests.blood`](../audit_tests.blood), [`storage.blood`](../storage.blood), [`api_http.blood`](../api_http.blood)

Aby spełnić twarde wymagania działów bezpieczeństwa (CMS: *kto zmienił, zaakceptował, zaplanował, opublikował, wyłączył politykę?*) oraz zgodności/RODO (*kto kiedy na co się zgodził — oraz że następnego dnia konsultant BOK po telefonie od klienta odznaczył zgodę w jego imieniu?*), **bez zaszywania modelu zgód ani tabel użytkowników w rdzeniu**, `bd` wprowadza generyczną warstwę audytu:

1. **Zewnętrzne wiązanie tożsamości (`PrincipalRef`):**
   - Zamiast trzymać konta w `bd`, każde zdarzenie wiąże `{ idp, subject, display, kind }` — np. `corp-oidc:emp-402` („Marek Nowak (BOK)”, `human`) albo `ciam:cust-7781` („Klient #7781”, `customer`).
   - Niemutowalne `(idp, subject)` gwarantuje spójność z firmowym IdP / CIAM / SIEM nawet po zmianie nazwiska, odejściu pracownika czy usunięciu konta, a snapshot `display` pozostaje czytelny po latach bez zapytań do LDAP.
2. **Podwójna tożsamość (`AuditContext`: `actor` + opcjonalne `on_behalf_of`):**
   - **Dzień 1 (klient sam na WWW):** `actor = ciam:cust-7781`, `on_behalf_of = None`, `channel = "self-service-web"`, `auth_context = "ciam:oidc:sms-mfa"`, `content_rev_ref = Some(rev_regulaminu_v3)`.
   - **Dzień 2 (konsultant BOK po telefonie):** `actor = corp-oidc:emp-402`, `on_behalf_of = Some(ciam:cust-7781)`, `channel = "call-center"`, `auth_context = "corp-oidc:mfa+voice-otp"`, `ticket_ref = Some("call-rec:20261229-99182")`, `reason = "Klient wycofal zgode telefonicznie"`, `content_rev_ref = Some(rev_regulaminu_v3)`.
   - Jedno zapytanie `GET /v1/audit?principal_sub=cust-7781&verify=true` (DSAR / audytor) zwraca oba zdarzenia chronologicznie; `GET /v1/audit?actor_sub=emp-402` pokazuje wszystkie działania konsultanta.
3. **Atomowość, archiwizacja wsadów Batch i *tamper-evidence*:**
   - Zdarzenia `AuditEvent` zapisują się **atomowo** w tym samym `Storage.commit` (zero częściowego zapisu po utracie zasilania).
   - Każde zdarzenie jest spięte łańcuchem hashy `prev_hash -> event_hash` (`ae1:...`, z prefiksowaniem długości każdego pola) — `verify_audit_chain()` wykrywa modyfikację nawet pojedynczego bajtu na dysku w `Storage.Kv`.
   - `POST /v1/batch/apply` atomowo archiwizuje **surowy plik TSV / skrypt** (`GET /v1/audit/payload/{id}`, tylko `Reviewer`/`Admin`).
   - Odrzucenia bezpieczeństwa (`403`, `401`, `409` brak akceptacji / konflikt idempotentności) trafiają do strumienia audytu jako `outcome: "denied"` (fail-closed).
   - Tryb **`IdentityMode.Strict`** (`BdApi(ApiConfig.strict(server_now))`) odrzuca żądania zapisu bez zweryfikowanych nagłówków tożsamości z bramki (`X-Actor-Idp` + `X-Actor-Sub`) kodem **`401 Unauthorized`** (zero anonimowego fallbacku).
   - Dla `MutableFast` politykę audytu deklarujesz bezpośrednio w `CollectionSchema.audit`: `AuditPolicy.Default` (bez audytu dla czystych stanów), `AuditPolicy.AllWrites` (audyt każdego zapisu, np. ceny live) lub `AuditPolicy.OnlyFields(["desc:*", "channel:*"])` (audyt wyłącznie przy faktycznej zmianie wartości pasujących pól, ignorując szum z synchronizacji ERP).

> Zobacz przykład: `blood run -- example 10` ([`example_10_enterprise_audit_and_delegated_identity`](../examples.blood)).

---

## 12. Cykl życia wydania i kampanii

Wydanie przechodzi `Pending → Armed → Entered → Ended`. Jeśli jego koniec minie, zanim zdąży wejść, dostaje stan `Expired`. Zajmuje się tym wyłącznie [`lifecycle.blood`](../lifecycle.blood): co sekundę w `serve`, przed każdym zapisem do encji i w CLI `promote-due`.

| Potrzeba redakcji | Wywołanie | Zasada |
| :--- | :--- | :--- |
| Kampania od–do | `POST /v1/campaigns` z `effective_at` i `effective_until` | po końcu wracają wartości sprzed kampanii |
| Zmiana na stronie w ramach kampanii | `POST /v1/entities/{id}/releases` z `campaign_id` | bez `effective_at` bierze start kampanii; kampania musi być jeszcze otwarta |
| Przesunięcie całości | `PATCH /v1/campaigns/{cid}` z nowym `effective_at` | czekające wydania przesuwają się o tyle samo, akceptacje zostają; gdy kampania już działa: `409 campaign_started` |
| Zmiana lub usunięcie końca | `PATCH /v1/campaigns/{cid}` z `effective_until` (`null` usuwa) | działa także w trakcie kampanii |
| Podgląd przed akceptacją | `?campaign={cid}` w `GET` encji, `/v1/rendered/{id}` i liście kolekcji, `campaign` w `mget` | wymaga prawa do podglądu, odpowiedź nie trafia do cache |
| Odwołanie | `POST /v1/campaigns/{cid}/revoke` | czekające wydania są rozbrajane, działające cofane |
| Nowa encja od wybranego dnia | `POST /v1/entities/{id}/releases` z całą treścią w `patch` | do startu odczyt daje `404`, a podgląd (`?as_of=`, `?campaign=`) już ją pokazuje |
| Wycofanie w wybranym dniu | `POST /v1/entities/{id}/releases` z `withdraw` (`true` albo `{kind, redirect_hint}`) zamiast `patch` | z `effective_until` encja sama wraca |
| Wycofanie od razu | `DELETE /v1/entities/{id}` | `409 entity_in_use`, gdy wskazują na nią inne żywe encje; `?force=true` to pomija |
| Co się wkrótce zmieni | `GET /v1/upcoming` (`until`, `limit`) | wszystkie starty i końce wydań oraz nakładek po czasie; `ready: false` znaczy, że zmiana czeka na akceptację albo rozwiązanie konfliktu |
| Co jest albo będzie niespójne | `GET /v1/problems` (`collection`, `scope`, `limit`, `cursor`) | reguły łamane teraz lub w zaplanowanej chwili, z przyczyną i wartościami pól |
| Co się zmieniło, dla innych systemów | `GET /v1/outbox` (`after_seq`, `limit`) | zdarzenia w kolejności zapisu; odbiorca pamięta ostatni `seq`; rola `Reviewer` lub `Admin` |

Te same zasady obejmują każdą encję. Rdzeń nie wie, czym jest strona: adresy, drzewo i przekierowania należą do aplikacji, a `redirect_hint` tylko dla niej przechowuje.

Wydanie, które wprowadziło encję, przy swoim końcu zabiera ją całą, razem z późniejszymi poprawkami, i zamyka wydania zaplanowane na niej. Wycofana encja wraca przez wydanie z całą treścią, `PUT` albo przywrócenie wersji: wydanie zmieniające tylko kilka pól jej nie przywraca i czeka.

Import wsadowy skierowany do kampanii tworzy w niej nowe encje i wycofuje usunięte. Import na żywo wycofuje je od razu, tak jak `DELETE`, i jest odrzucany, gdy wskazują na nie inne żywe encje.

Wydanie zmienia dokładnie te pola, które wpisał redaktor, także gdy ich wartość jest dziś taka sama jak na żywo. Dzięki temu można zaplanować powrót do obecnej treści po innym wydaniu. Gdy ktoś w międzyczasie zmieni to samo pole na żywo, wydanie czeka na decyzję (`resolve-conflict`).

Pole poprawione ręcznie w trakcie kampanii zostaje takie, jak je poprawiono: koniec ani odwołanie go nie cofa. Odwołanie wymienia takie pola w `collisions`.

> Zobacz przykład: `blood run -- example 13` ([opis](examples/13-campaign-lifecycle.md)).

Kampania `Atomic` czeka na wszystkich członków. Wydanie odwołane pojedynczo nadal ją wstrzymuje.

---

## 13. Reguła czasu (`TimeRule`)

Pole typu `TimeRule` mówi, kiedy coś działa. Rdzeń odpowiada tylko na dwa pytania: czy teraz działa i kiedy to się zmieni. Co z tego wynika (widoczny blok, otwarty salon, aktywna infolinia), decyduje aplikacja.

```json
{
  "from": "2026-12-01T00:00:00Z",
  "until": "2027-01-01T00:00:00Z",
  "time_zone": "Europe/Warsaw",
  "weekly": [{ "days": ["mon", "tue", "wed", "thu", "fri"], "from": "08:00", "to": "18:00" }]
}
```

Wystarczy jeden z kluczy `from`, `until`, `weekly`. Okno, którego `to` nie jest późniejsze niż `from`, kończy się następnego dnia, a `24:00` to koniec dnia. Godziny są godzinami z zegara na ścianie, więc nie przesuwają się przy zmianie czasu.

Odczyt w postaci zagnieżdżonej zwraca treść bez zmian, a obok niej odpowiedzi dla encji i dla tego, co dołączono w `refs`:

```json
"time_rules": { "hours:helpline": { "open": { "active": true, "changes_at": 1798736400 } } }
```

- Odpowiedź liczy się na chwilę odczytu, więc `?as_of=` pokazuje, co będzie działać w przyszłości. Bez `changes_at` stan już się nie zmieni.
- Odpowiedź w cache i jej `max-age` kończą się najpóźniej w chwili `changes_at`. Reguła nie potrzebuje zegara serwera ani zapisu.
- **Wspólny harmonogram to zwykła encja** z polem `TimeRule`, na którą wskazują inne. Jej zmianę planuje się i akceptuje jak każdą inną.
- `GET /v1/upcoming` pokazuje zaplanowane zmiany treści, a nie godziny z reguł: te powtarzają się co tydzień.
- Strefy podaje się nazwą IANA albo regułą POSIX. [`time_zones.blood`](../time_zones.blood) zna obecne reguły stref (wydanie 2026f), a nie ich dawne zmiany; gdy kraj zmieni zasady, tabelę trzeba wygenerować od nowa.

Kod: [`time_rule.blood`](../time_rule.blood), testy: [`time_rule_tests.blood`](../time_rule_tests.blood).
