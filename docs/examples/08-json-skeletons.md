# 08. JSON Byte Skeletons i `GET /v1/rendered/{id}` (składanie bez parsowania JSON)

> **Uruchom:** `blood run -- example 08` *(lub `blood run -- example skeleton`)*  
> **Kod:** [`example_08_json_skeleton_rendering`](../../examples.blood#L442-L464)

---

## Problem z życia

W przykładzie 04 zwracaliśmy znormalizowany wynik (`data` + `refs`), który jest świetny dla SPA i DataLoadera. Czasami jednak klient (np. SSR, aplikacja mobilna, prosty widget) chce dostać **gotowy, zagnieżdżony JSON strony w jednym strzale** — bez ręcznego łączenia referencji po stronie frontendu, ale też **bez zabijania CPU** wielokrotnym parsowaniem i serializacją tych samych poddokumentów!

`skeleton.blood` rozwiązuje to techniką **JSON Byte Skeletons**: encja nadrzędna jest zserializowana z góry do gotowych kawałków bajtów UTF-8 (z „dziurami” w miejscach `@ref(...)`), a w momencie odczytu silnik wyłącznie kopiuje gotowe bajty encji docelowych (`memcpy`) do jednego bufora — **zero parsowania JSON**.

---

## Co dzieje się krok po kroku

```mermaid
flowchart LR
    P1["Kawalek bajtow #0\n{\"entity_id\":\"offer:table\",\"fields\":{...,\"row:pro.product\":"]
    SLOT["Slot ref[0] -> prod:fiber\n(wklej gotowe bajty liscia!)"]
    P2["Kawalek bajtow #1\n}}"]
    OUT["Gotowy bajtowy JSON\n(0 parsowania, 473 ns z LiveSnapshot HIT!)"]

    P1 --> SLOT --> P2 --> OUT
```

1. **Bezpośrednia materializacja szkieletu (`materialize_skeleton` + `stitch_skeleton`):**
   - `offer:table` kompiluje się do szkieletu z **1 slotem referencyjnym** (`prod:fiber`).
   - `materialize_leaf_bytes` przygotowuje bajty produktu, a `stitch_skeleton` skleja całość w jeden bufor `204 B`.
2. **HTTP `GET /v1/rendered/offer:table?scope=global,PL,PL/pl-PL` (Live):**
   - Zwraca gotowy zagnieżdżony JSON z `prod:fiber` (`price: "99.99"`) wklejonym wprost pod `row:pro.product`.
   - Cache'uje gotowe bajty w `Storage` z `Cache-Tag: entity:offer:table,entity:prod:fiber` (w benchmarku `-O3` dla strony 30-ofertowej: **`472.9 ns`** z cache — **138× szybciej** niż składanie i kodowanie JSON od zera!).
3. **HTTP `GET /v1/rendered/offer:table?...&as_of=2500` (Podgląd przyszłości dla `Editor`):**
   - Ten sam mechanizm składa stronę dla `t = 2500` (wklejając przyszłą cenę `79.99` oraz CTA `"Zgarnij Majowke!"`) i automatycznie ustawia `Cache-Control: private, no-store`.
4. **Bezpieczeństwo wbudowane w renderer:**
   - Poprawne escapowanie bajtów kontrolnych RFC 8259 (`\x00..\x1F`),
   - Pomijanie `Val.Tombstone`,
   - Ochrona przed cyklami referencji (zamiast nieskończonej rekurencji emituje `{"$ref":"..."}`),
   - Brakująca lub wycofana referencja (`K2-5`) renderuje się czysto jako `null`.

---

## Rzeczywisty wynik uruchomienia

```text
=== Example 08: JSON Byte Skeletons & GET /v1/rendered/{id} ===
Skeleton slots: 1 ref(s), stitched bytes=204
GET /v1/rendered/offer:table (LIVE, status=200, Cache-Tag=entity:offer:table,entity:prod:fiber)
  {"entity_id":"offer:table","fields":{"headline":"Oferta Swiatlowodowa 2027","row:pro.cta":"Zamow teraz","row:pro.product":{"entity_id":"prod:fiber","fields":{"name":"Swiatlowod 1 Gb/s","price":"99.99"}}}}
GET /v1/rendered/offer:table (as_of=2500, status=200, Cache-Control=private, no-store)
  {"entity_id":"offer:table","fields":{"headline":"Oferta Swiatlowodowa","row:pro.cta":"Zgarnij Majowke!","row:pro.product":{"entity_id":"prod:fiber","fields":{"name":"Swiatlowod 1 Gb/s","price":"79.99"}}}}
```

---

## Gdzie szukać w kodzie

- Scenariusz: [`example_08_json_skeleton_rendering`](../../examples.blood#L442-L464)
- `ReadCache` i zbuforowane renderowanie `GET /v1/rendered/{id}`: [`read_cache.blood`](../../read_cache.blood), [`engine.blood`](../../engine.blood)
- Endpoint `GET /v1/rendered/{id}`: [`api_http.blood`](../../api_http.blood)

---

[← Poprzedni: 07. Wydania i reguły](07-releases-and-rules.md) | [Spis przykładów](README.md) | [Następny: 09. Headless Batch / ImpEx →](09-batch-impex.md)
