# 09. Headless Batch / ImpEx (TSV z Excela + Skrypt arkuszowy + Dowolne domeny)

> **Uruchom:** `blood run -- example 09` *(lub `blood run -- example batch` / `impex`)*  
> **Kod:** [`example_09_batch_tsv_and_script`](../../examples.blood#L572-L640)  
> **Druga domena (Logistyka — dowód braku hardcode'u):** [`logistics_shipping_zones_profile`](../../batch_tests.blood#L602-L742)

---

## Problem z życia

Klasyczny Hybris ImpEx ma dwa dobrze znane problemy:
- dla zwykłych redaktorów / biznesu jest nieczytelny i groźny (łatwo popsuć cały katalog jednym złym nagłówkiem),
- dla power-userów brakuje mu bezpiecznego **planu zmian („było → będzie”)**, formuł między rekordami, wykrywania literówek zanim cokolwiek się zapisze oraz atomowości + idempotentności.

`bd` daje **dwa formaty wejścia kompilowane do jednego silnika (`BatchProgram`)**, przy czym **rdzeń nie ma zaszytej żadnej domeny biznesowej** — każda aplikacja wstrzykuje własne kolekcje, nazwy kolumn, serie przedziałów (`RangeSeriesSpec`), walidatory i reguły akceptacji przez `BatchProfile` + `BatchRegistry`.

---

## Jak podpinasz własną domenę (zero hardcode'u w rdzeniu)

Domyślny `BdApi(ApiConfig.dev())` ma pusty `BatchRegistry` (zwraca `404`). Aplikacja konfiguruje swoje domeny przez Schema-as-Code i wstrzykuje je w `BdApi(cfg)` (`ApiConfig`):

| Element profilu (`BatchProfile`) | Demo A: Oferty (`examples.blood`) | Demo B: Logistyka (`batch_tests.blood`) |
| :--- | :--- | :--- |
| `?collection=` | `offers` | `shipping_zones` |
| Prefiks ID i lista | `offer:`, lista `Oferty`, ID `Kod oferty` | `zone:`, lista `Strefy`, ID `Kod strefy` |
| Seria przedziałów (`RangeSeriesSpec`) | `Oferty › Ceny`, prefiks `price:`, typ `Money`, `Od miesiąca`..`Do miesiąca` | `Strefy › Stawki`, prefiks `rate:`, typ `Int`, `Od km`..`Do km` (od `0`!), `default_meta: "PLN"` |
| Governance | `SchemaRegistry` + `ContentRule` (cena promocyjna nie wyższa niż zwykła) + `ApprovalRule` (spadek `>= 30%` → `pricing`) | `SchemaRegistry` + `IntRange(max_kg)` |

---

## Co dzieje się krok po kroku w przykładzie 09

Na starcie w bazie istnieją dwie oferty Live: `offer:love-24` (`100.00`, `order=10`) oraz `offer:love-12` (`120.00`, `order=20`).

### Krok 1 — Wklejenie tabeli TSV z Excela (`POST /v1/batch/plan` → `POST /v1/batch/apply`)

```tsv
Zmiana	ZGL-1024 Ceny zimowe
Oferty	dodaj lub zmień
Kod oferty	Nazwa	Cena	Wyróżnienie	Ceny	Pozycja
*			Hit Zima		
love-24		= -15%		1-6: 30; 7-24: 85	
love-12		= @love-24 + 20			początek
```

Zobacz ile rzeczy dzieje się w tych 6 linijkach:
- **Wiersz domyślny (`*`):** ustawia `Wyróżnienie = "Hit Zima"` dla wszystkich wierszy, które nie podały własnej wartości.
- **Pusta komórka = bez zmian:** kolumna `Nazwa` zostaje nietknięta.
- **Formuły w komórkach:** `love-24` liczy nową cenę `= -15%` (`100.00 → 85.00`), a `love-12` odwołuje się do **już przeliczonej** wartości `= @love-24 + 20` (`85.00 + 20 = 105.00`) — kolejność wierszy w pliku nie ma znaczenia!
- **Inline `RangeSeries`:** `1-6: 30; 7-24: 85` kompiluje się do kluczowanych pól `price:1-6.amount = 30` i `price:7-24.amount = 85` z walidacją nienachodzenia przedziałów (także wobec przedziałów zapisanych już w bazie!).
- **Kolumna `Pozycja`:** `love-12` dostaje `początek` (silnik wylicza nowe wartości `order`, wykrywając duplikaty i cykle).
- **`/v1/batch/plan`** zwraca gotowy pod UI JSON `BatchPlanDto` („było → będzie”, wszystkie błędy naraz z podpowiedziami Levenshteina po polsku, wymagane role i `plan_hash`), **nic nie zapisując**.
- **`/v1/batch/apply`** z nagłówkiem `X-Idempotency-Key: ZGL-1024` zapisuje wszystko atomowo w **jednym `Storage.commit_batch`** (rewizje + CAS + inwalidacja cache + trwała idempotentność + zarchiwizowany surowy plik TSV + `AuditEvent`).

### Krok 2 — Skrypt arkuszowy dla power-userów (`?format=script`)

```text
Zmiana: ZGL-1025 Skrypt 36m
$vip
  dopisek: Cena {cena} zl/mies.
+love-36 like love-24
  $vip
  umowa: 36
  cena = @love-24.cena - 10%
```

- **`$vip`:** makro wstawiające szablon z interpolacją `{cena}` (obliczoną po wyliczeniu formuły!).
- **`+love-36 like love-24`:** tworzy nowy rekord na bazie istniejącego `love-24`, nadpisuje `umowa: 36` i wylicza `cena = @love-24.cena - 10%` (`85.00 - 10% = 76.50`).
- **Niezależność od kolejności:** możesz dowolnie przemieszać kolejność bloków i linii w skrypcie — wynik i `plan_hash` będą identyczne (udowodnione przez 150-próbowy test PBT w [`batch_tests.blood`](../../batch_tests.blood)).

### Krok 3 — Tryb wbudowany (Embedded CLI / worker bez HTTP)

Ten sam silnik można wywołać bezpośrednio w procesie (`parse_script_batch` → `plan_batch_program` → `apply_batch_plan`), np. z CLI lub workera migracyjnego.

---

## Rzeczywisty wynik uruchomienia

```text
=== Example 09: Headless Batch / ImpEx (TSV + Power-User Script + HTTP) ===
POST /v1/batch/plan  (TSV, status=200):   1133 B JSON diff
POST /v1/batch/apply (TSV, status=200):  {"change_name":"ZGL-1024 Ceny zimowe","idempotency_key":"ZGL-1024","plan_hash":"bp1:8664750794037273083","applied_count":2,"replayed":false,"rev_ids":[3,4]}
POST /v1/batch/apply (Script, status=200): {"change_name":"ZGL-1025 Skrypt 36m","idempotency_key":"ZGL-1025","plan_hash":"bp1:4034957972048286112","applied_count":1,"replayed":false,"rev_ids":[5]}
Embedded apply_batch_plan (CLI): applied=1, revs=1
```

---

## Co ten przykład udowadnia

1. **Jedno narzędzie dla redaktora i power-usera:** Excel/TSV i zwięzły skrypt przechodzą dokładnie ten sam solver zależności, walidacje i governance.
2. **100% agnostyczność domenowa:** silnik obsługuje zarówno oferty telekomowe (`price:`, `Money`), jak i strefy logistyczne (`rate:0-50.cost`, `Int`, `PLN`) bez zmiany ani jednej linii rdzenia.
3. **Szybkość:** leniwe ładowanie `O(1)` planuje 1 rekord w katalogu 1 000 rekordów w **`11.1 µs`**, a 200 rekordów z pełnym governance w **`2.8 ms`**.

---

## Gdzie szukać w kodzie

- Konfiguracja demo `offers` + scenariusz: [`examples.blood`](../../examples.blood#L613-L780)
- Test drugiej domeny (Logistics Shipping Zones): [`batch_tests.blood`](../../batch_tests.blood#L602-L742)
- Rdzeń Batch (`RangeSeriesSpec`, `BatchProfile`, `BatchRegistry`, parsery, solver): [`batch_model.blood`](../../batch_model.blood), [`batch_table.blood`](../../batch_table.blood), [`batch_script.blood`](../../batch_script.blood), [`batch_engine.blood`](../../batch_engine.blood)
- Decyzje architektoniczne: [`ADR-006` i `ADR-012`](../DECISIONS.md)

---

[← Poprzedni: 08. JSON Byte Skeletons](08-json-skeletons.md) | [Spis przykładów](README.md) | [Następny: 10. Audyt Enterprise i podwójna tożsamość →](10-audit-and-identity.md)
