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

## ADR-004: `service Storage` jako efekt w Bloodzie + atomowy `WriteBatch` i `cas_ref`

- **Kontekst:** Platforma musi działać zarówno w startupie / devie (jedno binarium, zero opsów), jak i w korporacji (wymagane HA, replica sety, backupy PITR na PostgreSQL lub MongoDB).
- **Decyzja:** Cały rdzeń komunikuje się z bazą wyłącznie przez wąski efekt `service Storage` (15 operacji). W PoC zaimplementowano dwa adaptery: `Storage.Memory` (`caps: []`) i `Storage.Kv` (wbudowany crash-safe LSM+WAL z `pkg/kv`). Zapis rewizji i licznika odbywa się w jednym atomowym `WriteBatch`, a publikacja wspiera optymistyczny Compare-And-Swap (`cas_ref`).
- **Konsekwencje:**
  - `+` Logika biznesowa, testy i HTTP API nie zależą od konkretnej bazy.
  - `+` `Storage.Kv` daje ~123k rev/s w `WriteBatch` i pełną deterministyczną testowalność awarii na `SimDisk`/`SimFs`.
  - `+` Kontrakt mapuje się bezpośrednio na `pkg/pg` (`COPY IN` + `UPDATE ... WHERE rev = $1`) oraz MongoDB (Replica Set + `findOneAndUpdate`).
  - `−` Zapytania analityczne/pełnotekstowe będą wymagały osobnej warstwy indeksów/projekcji po stronie adaptera.

---

## ADR-005: CQRS-lite Materialized Live Read z odwrotną inwalidacją zależności (`sdep`)

- **Kontekst:** Składanie 3 warstw wymiarów + łańcucha `parent` + kodowanie JSON dla 200-wierszowej Tabeli Ofertowej (79 KB JSON) zajmuje w locie ~175 µs i 236 alokacji. Dla podglądu przyszłości (`as_of`) jest to świetne, ale dla gorącego ruchu `Live` zbędne.
- **Decyzja:** Dodano warstwę pre-materializowanych snapshotów `LiveSnapshot` zapisujących gotowy JSON wraz z odwrotnym indeksem zależności `sdep:<ref_entity>|<snap_key>`. Każda publikacja lub hotfix na encji automatycznie usuwa wszystkie zależne snapshoty. Zapytania preview (`as_of != now`, `overlays`, `pins`) zawsze omijają cache.
- **Konsekwencje:**
  - `+` Czas odpowiedzi spada z **175 µs → 2.11 µs (82.7× szybciej)**, a alokacje z **236 → 7 (33.7× mniej)**.
  - `+` Zmiana ceny w podpiętym `prod:fiber` natychmiast unieważnia snapshot `offer:table`.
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
  1. Wyczerpujący model checking (`verify.spec.explore`) dla trybu ścisłego i otwartego,
  2. **Conformance testing (`verify.spec.conform`)** podpinający **prawdziwy kod `engine.blood`** pod specyfikację (zero dryfu model–kod),
  3. **Mutation gates (`verify.assert_all_break`)** z 4 celowo zepsutymi wariantami modelu,
  4. Property-based testing (`merge3`) i deterministyczne scenariusze awarii dysku (`SimDisk` + `SimFs`).
- **Konsekwencje:**
  - `+` Już na etapie PoC `verify.conform` wykrył 2 realne rozjazdy (semantyka `live` po edycji opublikowanego `R2` oraz rodzic w łańcuchu hotfixów).
  - `+` Cały pakiet 20+ testów (włącznie z formalnymi dowodami i chaosem dyskowym) wykonuje się w kilka sekund lokalnie i w CI.
  - `−` Każda zmiana reguł workflow wymaga spójnej aktualizacji specyfikacji w `verify_model_tests.blood` (co jest celową barierą bezpieczeństwa).

---

## ADR-008: `ReleaseChain` (`based_on` / `candidate` / `armed_live`) i propagacja w przód z bramką `K2-1`

- **Kontekst:** Gdy wiele kampanii (np. Poniedziałek, Black Weekend, Święta) i równoległych hotfixów dotyka tego samego elementu w różnych terminach, samo gałęziowe commitowanie (`engine.blood`) nie wystarcza do automatycznego przekładania hotfixów na przyszłe wydania i bezpiecznego cofania już opublikowanych zmian.
- **Decyzja:** Zaadaptowaliśmy i rozbudowaliśmy agregat [`ReleaseChain`](../chain.blood) z projektu `uber-cms`, przechowujący dla każdego przyszłego wydania jawne `(based_on, candidate, armed_live, armed_at)` oraz niemutowalną oś czasu `timeline`. Propagacja hotfixów i edycji działa atomowo przez `merge3_maps` z walidacją każdego downstreamowego kandydata przed zatwierdzeniem. Spóźnione akceptacje wchodzą w `max(it.at, it.armed_at, last_timeline_at)`, gwarantując niemutowalność przeszłości (`K2-4.2`).
- **Weryfikacja:** Pełny port specyfikacji `ReleaseChain.tla` w [`chain_verify_tests.blood`](../chain_verify_tests.blood) z `verify.spec.conform` na prawdziwym `chain.blood`, mutation gates dla `K2-1` i `K2-3`, oraz 150-próbowy PBT (`verify.property`).
- **Konsekwencje:**
  - `+` Hotfix z innego pola przechodzi bez konfliktu przez cały łańcuch przyszłych wydań bez unieważniania zgód (`K2-2`).
  - `+` Chirurgiczny `revoke` po wejściu (`K2-4`, `K3-3`) zachowuje późniejsze hotfixy, a w razie naruszenia walidatorów przechodzi w kontrolowane `Withdrawn` (`K2-5`).
  - `−` Zapis w łańcuchu ma koszt proporcjonalny do liczby przyszłych zaplanowanych wydań jednego elementu (liniowy, zazwyczaj kilka–kilkanaście pozycji).

---

## ADR-009: Deklaratywne reguły akceptacji (`ApprovalRule`), kanoniczny `PreviewToken` i `ContentValidator`

- **Kontekst:** Stała liczba akceptacji (np. "zawsze 2 recenzentów") nie odpowiada realnym procesom biznesowym (zmiana ceny o >10% wymaga CFO, zmiana `seo.*` wymaga SEO, a literówka w opisie nie wymaga żadnej akceptacji). Równocześnie okno przeglądarki recenzenta mogło zostać otwarte przed zmianą bazy lub konfiguracji reguł.
- **Decyzja:** W [`rules.blood`](../rules.blood) wprowadziliśmy reguły akceptacji ewaluowane wyłącznie na różnicy pól (`FieldDiff` — zero kodu użytkownika w regułach), `config_hash` konfiguracji oraz jedną funkcję `compute_preview_token` (`pt1:...`). W [`chain.blood`](../chain.blood) dodaliśmy 8 deklaratywnych walidatorów (`RequiredField`, `RequiredIf`, `TextMinLen`, `TextMaxLen`, `NonNegativeMoney`, `PriceAtMost`, `IntRange`, `AllowedValues`) sprawdzanych przy zapisie i propagacji.
- **Konsekwencje:**
  - `+` Zero pasujących reguł = zero narzutu i natychmiastowe uzbrojenie wydania.
  - `+` Powrót `A -> B -> A` jest deterministyczny, a nieaktualny preview (`base_hash`, `epoch`, `config_hash`) jest twardo odrzucany.
  - `+` `ApprovalRequest` jako typowana struktura eliminuje pomyłki kolejności parametrów `str` (wymuszone przez `blood lint`).

---

## ADR-010: Bajtowe szkielety JSON (`JsonSkeleton`) dla gorącej ścieżki odczytu wieloelementowych stron

- **Kontekst:** Renderowanie strony z 30 ofertami przez klasyczny populate (odczyt 31 encji + mapy + serializacja JSON na każdy request) niepotrzebnie powtarza parsowanie i kodowanie JSON dla niezmiennych szablonów i liści.
- **Decyzja:** W [`skeleton.blood`](../skeleton.blood) i endpointcie `GET /v1/rendered/{id}` ([`api_http.blood`](../api_http.blood)) tniemy dokument nadrzędny na gotowe fragmenty bajtowe (`parts: Vec<Vec<u8>>`) i sloty referencji (`refs: Vec<str>`), a na ścieżce odczytu zszywamy wyłącznie surowe bajty (`stitch_skeleton`, `null` dla brakujących/wycofanych encji zgodnie z `K2-5`).
- **Konsekwencje:**
  - `+` W benchmarku `-O3` dla strony 30-ofertowej: **`394 ns` mediany** vs `69.5 µs` dla naiwnego populate (**176× szybciej**, `1.4 MiB` RSS).
  - `+` Spójność referencyjna z `ReadContext` (działa identycznie dla Live i podglądu przyszłości `as_of`).
  - `−` Wymaga zachowania kanonicznej listy `Cache-Tag` dla unieważniania CDN/cache po zmianie dowolnego liścia.

---

## ADR-011: Obowiązkowa idempotentność komend (`CommandRunner`, właściwość `P1b`)

- **Kontekst:** Ponawianie żądań sieciowych (retry po timeoutach, podwójne kliknięcia w UI) w systemach z akceptacjami i hotfixami bez idempotentności prowadzi do duplikatów zdarzeń i niespójnych błędów.
- **Decyzja:** [`CommandRunner`](../command.blood) wymusza niepusty `idempotency_key` oraz `request_hash`. Powtórzone wywołanie z tym samym kluczem i hashem zwraca zapisany wynik bez ponownego wykonania; inny hash zwraca `IdempotencyConflict`; błąd wykonania nie zostawia żadnego śladu w cache ani logu audytowym (`P1b`).

---

## ADR-012: Headless Batch / ImpEx (`bloodpex` w Blood `0.0.25`) nad kluczami biznesowymi zamiast indeksów JSON Patch

- **Kontekst:** Edycja masowa (oferty, schodki cenowe, naklejki, listy) wymaga zarówno prostego wklejania tabel z Excela/UI, jak i zwięzłego skryptu dla zaawansowanych użytkowników — ale bez ryzyka klasycznego ImpExa i bez kruchości indeksów tablicowych `/0/prices/1/amount` (wskazanych jako słaby punkt w `impex-handoff.md`).
- **Decyzja:** Zintegrowaliśmy silnik wsadowy ([`batch_model.blood`](../batch_model.blood), [`batch_table.blood`](../batch_table.blood), [`batch_script.blood`](../batch_script.blood), [`batch_engine.blood`](../batch_engine.blood)) bezpośrednio z jądrem `bd`, rezygnując z osobnego celu WASM na rzecz czystego, szybkiego API headless (`POST /v1/batch/plan`, `POST /v1/batch/apply`):
  1. **Jeden IR (`BatchProgram`):** tabele TSV (z wierszem domyślnym `*`, formułami w komórkach, inline schodkami `1-6: 30; 7-24: 85` i kolumną `Pozycja`) oraz skrypt arkuszowy przechodzą identyczny graf zależności, pierwszeństwo i walidacje.
  2. **Stabilne klucze biznesowe:** schodki cenowe są adresowane kluczami `price:<od>-<do>.amount`, a nie pozycją w tablicy, dzięki czemu `merge3`, `ApprovalRule` i `seen_hash` nigdy nie trafią w niewłaściwy wiersz.
  3. **Idempotentność przed ponownym planowaniem:** endpoint `POST /v1/batch/apply` sprawdza cache `CommandRunner` pod `(X-Idempotency-Key, hash żądania)` zanim przeliczy plan na zmienionym już stanie — gwarantując bezpieczne retry (`replayed: true`) nawet przy podanym `X-Expected-Plan-Hash`.
- **Weryfikacja:** 150-próbowy PBT niezależności od kolejności bloków i linii (`verify.property`), testy wielokomórkowych błędów PL z podpowiedziami Levenshteina, cykli zależności, konfliktów równorzędnych, walidacji referencji katalogowych oraz pełny test HTTP `plan`/`apply`/retry.

---

## Uwaga bezpieczeństwa (Blood pre-alpha)

Zgodnie z dokumentacją Blood `0.0.25`, wbudowane `pkg/tls` oraz kryptografia są **nieaudytowane**. W `rules.blood` świadomie użyliśmy deterministycznego hashowania FNV-1a zamiast nieaudytowanego `std.crypto`. W środowiskach produkcyjnych terminacja TLS oraz uwierzytelnianie (OIDC/JWT) powinny stać przed silnikiem `bd` (np. Caddy / Envoy / ALB), a sam proces `bd` powinien słuchać na prywatnym interfejsie (`127.0.0.1` / sieć wewnętrzna).
