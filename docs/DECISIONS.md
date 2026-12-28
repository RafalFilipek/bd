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

## Uwaga bezpieczeństwa (Blood pre-alpha)

Zgodnie z dokumentacją Blood `0.0.25`, wbudowane `pkg/tls` oraz kryptografia są **nieaudytowane**. W środowiskach produkcyjnych terminacja TLS oraz uwierzytelnianie (OIDC/JWT) powinny stać przed silnikiem `bd` (np. Caddy / Envoy / ALB), a sam proces `bd` powinien słuchać na prywatnym interfejsie (`127.0.0.1` / sieć wewnętrzna).
