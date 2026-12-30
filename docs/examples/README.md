# Przewodnik po przykładach `bd` (Punkt wejścia)

Sam kod w [`examples.blood`](../../examples.blood) pokazuje *jak wywołać API w Bloodzie*, ale nie tłumaczy **dlaczego dany mechanizm istnieje** ani **jakie problemy z prawdziwego CMS / PIM / CRM / RODO rozwiązuje**.

Ten katalog jest **ludzkim punktem wejścia** do uruchamialnych scenariuszy. Przykłady 11 i 12 mają na razie sam kod. Każdy przewodnik:
- zaczyna od **konkretnego problemu z życia**,
- pokazuje **dane wejściowe i efekt krok po kroku** (tabele, diagramy, requesty HTTP, TSV, skrypty),
- prezentuje **prawdziwy wynik z terminala** (`blood run -- example XX`),
- linkuje dokładnie do odpowiednich linii w [`examples.blood`](../../examples.blood) i plikach rdzenia.

> Przykłady są automatycznie weryfikowane przez `blood test` ([`examples_tests.blood`](../../examples_tests.blood)), więc dokumentacja opisuje wyłącznie działający, przetestowany kod.

---

## Od czego zacząć? (Ścieżki czytania)

Wybierz ścieżkę zależnie od tego, co chcesz najpierw zrozumieć:

| Jeśli interesuje Cię… | Przeczytaj w tej kolejności |
| :--- | :--- |
| **Model treści, wersjonowanie, akceptacje i kampanie** *(CMS / e-commerce)* | [01 Warstwy](01-layered-overlays.md) → [02 Workflow & Hotfix](02-approvals-and-hotfixes.md) → [03 Podgląd w przyszłości](03-time-travel-preview.md) → [07 Wydania i reguły](07-releases-and-rules.md) → [13 Cykl życia kampanii](13-campaign-lifecycle.md) |
| **Wydajność odczytu, HTTP API, cache i trwałość dyskowa** *(Backend / Infra)* | [04 HTTP & Cache](04-http-cache-and-mget.md) → [05 Schemat & 3 tryby](05-schema-and-modes.md) → [06 Storage.Kv & Crash](06-kv-storage-and-crash.md) → [08 JSON Skeletons](08-json-skeletons.md) |
| **Edycja masowa z Excela / skrypty (następca ImpEx)** *(Ops / Power-User)* | [09 Batch / ImpEx (TSV + Skrypt + dowolne domeny)](09-batch-impex.md) |
| **Bezpieczeństwo, zgody RODO, BOK i 100% audytowalność** *(Security / Compliance)* | [05 Schemat & 3 tryby](05-schema-and-modes.md) → [10 Audyt Enterprise i Podwójna Tożsamość](10-audit-and-identity.md) |

---

## Mapa przykładów

| # | Przewodnik | Jaki problem rozwiązuje? | Komenda | Kod |
| :---: | :--- | :--- | :--- | :--- |
| **01** | [Warstwy, `Tombstone` i `FieldOrigin`](01-layered-overlays.md) | Jedna tabela ofertowa na wiele rynków i języków bez kopiowania dokumentów (`global → PL → PL/pl-PL`) | `blood run -- example 01` | [`example_01`](../../examples.blood#L36-L66) |
| **02** | [Akceptacje, cofnięcia, draft na zaakceptowanej wersji i hotfix](02-approvals-and-hotfixes.md) | Jak zrobić pilny hotfix albo nowy draft bez psucia już zaakceptowanej wersji czekającej na wydanie | `blood run -- example 02` | [`example_02`](../../examples.blood#L68-L157) |
| **03** | [Podgląd w przyszłości (`as_of`), wygasanie i `pins`](03-time-travel-preview.md) | Jak zobaczyć stronę „za miesiąc o 10:00” w wybranej wersji draftu i nie dopuścić tam zwykłego użytkownika | `blood run -- example 03` | [`example_03`](../../examples.blood#L159-L199) |
| **04** | [HTTP API, znormalizowane referencje, cache i `/v1/mget`](04-http-cache-and-mget.md) | Szybki odczyt bez pułapki `depth`, automatyczne czyszczenie cache przy zmianie produktu i DataLoader | `blood run -- example 04` | [`example_04`](../../examples.blood#L201-L249) |
| **05** | [Schema-as-Code i 3 tryby kolekcji](05-schema-and-modes.md) | Jedno jądro dla wolno zmiennych stron (`Versioned`), szybkich stanów (`MutableFast`) i niemutowalnych zgód (`AppendOnly`) | `blood run -- example 05` | [`example_05`](../../examples.blood#L251-L385) |
| **06** | [Trwały `Storage.Kv`, paczki WAL i awaria zasilania](06-kv-storage-and-crash.md) | Atomowy import wielu rekordów na dysk, obsługa pełnego dysku (`ENOSPC`) i odtwarzanie po twardym restarcie | `blood run -- example 06` | [`example_06`](../../examples.blood#L387-L440) |
| **07** | [Kilka wydań jednej oferty, reguły akceptacji i cofnięcie po starcie](07-releases-and-rules.md) | Wydania, nakładka i pilne poprawki na jednej ofercie: kto co podpisuje, kiedy powstaje konflikt i co zostaje po cofnięciu | `blood run -- example 07` | [`example_07`](../../example_releases.blood) |
| **08** | [JSON Byte Skeletons i `GET /v1/rendered/{id}`](08-json-skeletons.md) | Składanie gotowego JSON-a z bajtów bez ponownego parsowania (`~473 ns` z cache) dla Live i podglądu w przyszłości | `blood run -- example 08` | [`example_08`](../../examples.blood#L442-L464) |
| **09** | [Headless Batch / ImpEx (TSV + Skrypt + dowolna domena)](09-batch-impex.md) | Masowe zmiany z Excela i skryptu arkuszowego bez zahardkodowanych domen (`RangeSeriesSpec`, `BatchRegistry`, plan/diff, atomowy apply) | `blood run -- example 09` | [`example_09`](../../examples.blood#L567-L635) |
| **10** | [Audyt Enterprise, podwójna tożsamość i łańcuch hashy](10-audit-and-identity.md) | 100% audytowalność (CMS + RODO/BOK): kto działał, w czyim imieniu, z jakiego kanału, na jakiej wersji regulaminu + wykrywanie manipulacji na dysku | `blood run -- example 10` | [`example_10`](../../examples.blood#L637-L689) |
| **13** | [Cykl życia kampanii na własnym schemacie](13-campaign-lifecycle.md) | Kampania od–do na całej stronie: podgląd przed akceptacją, przesunięcie w jednym miejscu, samoczynny koniec i odwołanie w trakcie | `blood run -- example 13`, w przeglądarce `blood run -- campaign-demo` | [`example_13`](../../example_campaign.blood#L28-L151) |

---

## Jak uruchomić przykłady lokalnie

```bash
# Uruchom jeden wybrany przykład (po numerze albo po aliasie)
blood run -- example 01        # albo: blood run -- example layers
blood run -- example 09        # albo: blood run -- example batch
blood run -- example 10        # albo: blood run -- example audit
blood run -- example 13        # albo: blood run -- example campaign

# Uruchom cały przegląd 01..13 naraz
blood run -- examples
```

Chcesz teraz podłączyć `bd` w **swoim własnym projekcie**? Przejdź do tutoriali wdrożeniowych:
- [`docs/tutorials/README.md`](../tutorials/README.md) — 4 praktyczne tutoriale end-to-end (własna domena + `BatchRegistry`, frontend + CDN, system zgód RODO + OIDC, migracje CI/CD + Ops).

Jeśli szukasz pełnej specyfikacji architektury i uzasadnień projektowych, zajrzyj również do:
- [`docs/CONCEPTS.md`](../CONCEPTS.md) — zbiorcze omówienie mechanizmów i niezmienników (`K2-1`..`K3-3`),
- [`docs/DECISIONS.md`](../DECISIONS.md) — dziennik decyzji architektonicznych (`ADR-001`..`ADR-017`).
