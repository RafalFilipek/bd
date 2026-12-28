# 05. Schema-as-Code i 3 generyczne tryby kolekcji (`Versioned`, `MutableFast`, `AppendOnly`)

> **Uruchom:** `blood run -- example 05` *(lub `blood run -- example schema`)*  
> **Kod:** [`example_05_schema_and_three_modes`](../../examples.blood#L254-L371)

---

## Problem z życia

W jednej platformie danych współistnieją trzy kompletnie różne klasy danych:
- **Treści CMS / PIM** (oferty, produkty, teksty prawne) — potrzebują historii rewizji, akceptacji, draftów i warstw językowych.
- **Dane szybko zmienne** (stany magazynowe, liczniki, ceny live z ERP) — tysiące nadpisań na sekundę, gdzie pełne drzewa Git-rewizji byłyby zbędnym narzutem.
- **Dzienniki decyzji / zgody RODO** — wpisów **nigdy nie wolno nadpisywać ani usuwać**; można tylko dopisywać kolejne zdarzenia, cytując dokładną niemutowalną rewizję treści regulaminu, na którą klient się zgodził.

Zamiast pisać 3 osobne systemy lub zaszywać w rdzeniu „moduł zgód”, `bd` udostępnia **3 generyczne tryby kolekcji** sterowane deklaratywnym schematem w kodzie (`SchemaRegistry`).

---

## Co dzieje się krok po kroku

W przykładzie rejestrujemy 5 kolekcji używających wszystkich trzech trybów:

| Kolekcja | Prefiks | Tryb (`CollectionMode`) | Co gwarantuje schemat |
| :--- | :--- | :--- | :--- |
| `product` | `prod:` | `Versioned` | Wymagane `name` i nieujemne `price` (`Money`) |
| `offer_table` | `offer:` | `Versioned` | Wildcardy `row:*.product` (`Ref` do istniejącego `product`) i `row:*.price` (`Money`), `strict_fields: true` |
| `stock` | `stock:` | `MutableFast` | `available` typu `Int` w zakresie `0..1_000_000`, nadpisywanie `O(1)` |
| `legal_text` | `legal:` | `Versioned` | Niemutowalna treść regulaminu, do której można się odwołać po `rev_id` |
| `decision_ledger` | `log:` | `AppendOnly` | Tylko dopisywanie (`channel`, `granted`) + opcjonalny `content_rev_ref` |

1. **Tryb `Versioned` + ochrona przed literówką i wiszącą referencją:**
   - Próba zapisu `row:pro.pirce` (literówka!) do `offer:1` zostaje odrzucona przez `strict_fields: true` błędem `SchemaViolation { field: "row:pro.pirce" }`.
   - Poprawny zapis `row:pro.product = @ref(prod:1)` weryfikuje, że cel `prod:1` **faktycznie istnieje** i należy do kolekcji `product`.
2. **Tryb `MutableFast` (`stock:1`):**
   - Nadpisujemy `available: 120 → 118` w czasie `O(1)` bez tworzenia łańcucha rewizji.
3. **Tryb `AppendOnly` (`log:user_7`) + referencja do wersji regulaminu:**
   - Zapisujemy `legal:rodo` jako niemutowalną rewizję `rev=#3`.
   - Dopisujemy 2 zdarzenia do `log:user_7` (`granted=true` o `t=100`, następnie `granted=false` o `t=200`), oba wskazujące dokładnie na `content_rev_ref = Some(3)`.
4. **Izolacja trybów (Mode Guard):**
   - Próba nadpisania dziennika `log:user_7` funkcją `schema_put_fast` zostaje **twardo odrzucona** błędem `ModeMismatch { expected: "AppendOnly", actual: "MutableFast" }`.

---

## Rzeczywisty wynik uruchomienia

```text
=== Example 05: Schema-as-Code & 3 Generic Collection Modes ===
Strict schema rejected typo 'row:pro.pirce': true
Versioned Offer Table committed:             rev=#2 (validated Ref -> prod:1)
MutableFast stock:1 latest available:        118
AppendOnly log:user_7 history len=2, latest granted=false (cited legal rev=#3)
Mode isolation blocked put_fast on ledger:   true
```

---

## Co ten przykład udowadnia

1. **Schema-as-Code obsługuje złożone komponenty:** wzorce typu `row:*.product` walidują dowolną liczbę wierszy w tabeli ofertowej bez sztywnych tablic.
2. **Zero modelu domenowego zgód w rdzeniu:** system zgód buduje się w 10 linijkach jako zwykła kolekcja `AppendOnly` wskazująca `content_rev_ref` na rewizję `Versioned`.
3. **Nie da się przypadkiem nadpisać rejestru `AppendOnly`:** `SchemaRegistry` wymusza izolację trybów na każdym zapisie.

---

## Gdzie szukać w kodzie

- Scenariusz: [`example_05_schema_and_three_modes`](../../examples.blood#L254-L371)
- `SchemaRegistry`, `CollectionSchema`, `FieldSpec`, `CollectionMode`: [`schema.blood`](../../schema.blood)
- Pełna audytowalność zgód i BOK przez HTTP: zobacz [10. Audyt Enterprise](10-audit-and-identity.md)

---

[← Poprzedni: 04. HTTP API i cache](04-http-cache-and-mget.md) | [Spis przykładów](README.md) | [Następny: 06. Trwały Storage.Kv i awaria zasilania →](06-kv-storage-and-crash.md)
