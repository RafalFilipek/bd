# 01. Warstwy (`global → PL → PL/pl-PL`), `Tombstone` i `FieldOrigin`

> **Uruchom:** `blood run -- example 01` *(lub `blood run -- example layers`)*  
> **Kod:** [`example_01_layered_offer_table`](../../examples.blood#L36-L66)

---

## Problem z życia

W klasycznym CMS (albo Hybrisie z ręcznym kopiowaniem między katalogami), gdy masz jedną dużą tabelę ofertową na 15 rynków i 20 języków, zmiana referencji do produktu albo układu wiersza wymaga kopiowania całych dokumentów. Redaktor nie wie też w UI, **skąd właściwie wzięła się dana wartość** — czy została odziedziczona z bazy globalnej, czy nadpisana lokalnie dla Polski.

`bd` rozwiązuje to przez **rzadkie delty (sparse patches)** nakładane warstwa po warstwie — dokładnie jak przezroczyste folie ułożone na sobie.

---

## Co dzieje się krok po kroku

W tym przykładzie budujemy jedną encję `offer:main` z **3 niezależnych warstw** (każda zapisana jako osobna niemutowalna rewizja):

```mermaid
flowchart TD
    L1["1. Warstwa global (rev #1)\nheadline = 'Fiber Plans'\nrow:pro.product = @ref(prod:fiber)\nrow:pro.price = 49.99\nrow:pro.badge = 'Most Popular'"]
    L2["2. Warstwa PL (rev #2)\nrow:pro.price = 199.99\nrow:pro.badge = Tombstone (usun)"]
    L3["3. Warstwa PL/pl-PL (rev #3)\nheadline = 'Oferta Swiatlowodowa'"]
    OUT["Wynik dla [global, PL, PL/pl-PL]\nheadline = 'Oferta Swiatlowodowa' (rev #3)\nrow:pro.product = @ref(prod:fiber) (rev #1)\nrow:pro.price = 199.99 (rev #2)\nrow:pro.badge -> BRAK (skasowane)"]

    L1 --> L2 --> L3 --> OUT
```

| Pole | Warstwa `global` | Warstwa `PL` | Warstwa `PL/pl-PL` | Wynik końcowy (`PL/pl-PL`) | Skąd pochodzi (`FieldOrigin`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `headline` | `"Fiber Plans"` | *(brak)* | `"Oferta Swiatlowodowa"` | **`"Oferta Swiatlowodowa"`** | `scope=PL/pl-PL`, `rev=#3` |
| `row:pro.product` | `@ref(prod:fiber)` | *(brak)* | *(brak)* | **`@ref(prod:fiber)`** | `scope=global`, `rev=#1` |
| `row:pro.price` | `49.99` | `199.99` | *(brak)* | **`199.99`** *(exact Decimal)* | `scope=PL`, `rev=#2` |
| `row:pro.badge` | `"Most Popular"` | **`Val.Tombstone`** | *(brak)* | *(pole usunięte)* | usunięte w `PL` |

### Dlaczego klucze wyglądają jak `row:pro.price`, a nie `rows[0].price`?

Indeksy tablicowe (`rows[0]`) psują się, gdy ktoś doda lub przestawi wiersz. Klucz biznesowy (`row:pro.price`) pozwala nadpisać pojedynczą komórkę na rynku `PL` bez dotykania reszty wiersza i bez konfliktów przy łączeniu zmian.

---

## Rzeczywisty wynik uruchomienia

```text
=== Example 01: Layered Overlays, Tombstone & FieldOrigin ===
Scope [global]:
  headline = "Fiber Plans"  [scope=global, src=live, rev=#1]
  row:pro.product = @ref(prod:fiber)  [scope=global, src=live, rev=#1]
  row:pro.price = 49.99  [scope=global, src=live, rev=#1]
  row:pro.badge = "Most Popular"  [scope=global, src=live, rev=#1]
Scope [global -> PL -> PL/pl-PL] (notice Tombstone removed 'row:pro.badge'):
  headline = "Oferta Swiatlowodowa"  [scope=PL/pl-PL, src=live, rev=#3]
  row:pro.product = @ref(prod:fiber)  [scope=global, src=live, rev=#1]
  row:pro.price = 199.99  [scope=PL, src=live, rev=#2]
```

---

## Co ten przykład udowadnia

1. **Zero duplikacji danych:** tłumacz w `PL/pl-PL` zapisuje wyłącznie `headline` — nie musi kopiować cen ani referencji produktowych.
2. **Jawne kasowanie odziedziczonych pól (`Val.Tombstone`):** rynek `PL` może ukryć globalny badge `"Most Popular"`, nie niszcząc go na innych rynkach.
3. **Gotowość pod przyszłe UI (`FieldOrigin`):** każde pole zna swój `scope_key`, `source_label` i `rev_id` — UI może wprost wyświetlić „dziedziczone z `global`” lub „nadpisane w `PL`”.
4. **Brak błędów zaokrągleń cen:** kwoty są przechowywane jako dokładny 96-bitowy `decimal.Decimal` (`Val.Money`), nigdy jako `float64`.

---

## Gdzie szukać w kodzie

- Scenariusz: [`example_01_layered_offer_table`](../../examples.blood#L36-L66)
- Model rewizji, `Val.Tombstone`, `FieldOrigin`: [`model.blood`](../../model.blood)
- Składanie warstw (`resolve_entity`): [`engine.blood`](../../engine.blood)

---

[← Spis przykładów](README.md) | [Następny: 02. Akceptacje, draft i hotfix →](02-approvals-and-hotfixes.md)
