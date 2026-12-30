# 03. Podgląd w przyszłości (`as_of`), wygasanie promocji i przypinanie wersji (`pins`)

> **Uruchom:** `blood run -- example 03` *(lub `blood run -- example timetravel`)*  
> **Kod:** [`example_03_time_travel_and_pins`](../../examples.blood#L159-L199)

---

## Problem z życia

Zespół marketingu chce zobaczyć w środę o 14:00:
> *„Jak dokładnie będzie wyglądała nasza tabela ofertowa **1 maja o północy**, kiedy wejdzie promocja na produkt `prod:fiber`, jeśli dodatkowo podepniemy nasz jeszcze nieopublikowany draft `R3` tabeli — i co stanie się po wygaśnięciu promocji 3 maja?”*

Jednocześnie zwykły klient (`Role.Viewer`) **pod żadnym pozorem nie może** podejrzeć przyszłych cen manipulując parametrem czasu!

---

## Co dzieje się krok po kroku

Na starcie scenariusz zasiewa (`seed_offer_table_scenario`) tabelę `offer:table`, która wskazuje przez `row:pro.product = @ref(prod:fiber)` na produkt `prod:fiber`:
- **Teraz (`now = 1500`):** `prod:fiber` ma cenę Live `99.99`.
- **Zaplanowana promocja majówkowa (`t = 2000 .. 3000`):** `prod:fiber` spada do `79.99`, a po `effective_until = 3000` automatycznie wraca do `99.99`.
- **Draft `R3` na `offer:table`:** dodaje badge `"HIT LATA (Draft)"` i zmienia `row:pro.cta` na `"Zgarnij Majowke!"`.

```mermaid
flowchart LR
    T1["t = 1500 (Live)\nprod:fiber = 99.99"]
    T2["t = 2500 (Podglad + pin R3)\nprod:fiber = 79.99\noffer:table = Draft R3\ncacheable = false"]
    T3["t = 3500 (Po wygasnieciu)\nprod:fiber = 99.99\n(promocja skonczyla sie o t=3000)"]

    T1 --> T2 --> T3
```

1. **Próba podglądu przez `Role.Viewer` (`as_of = 2500`):**
   - `resolve_graph` natychmiast odrzuca żądanie błędem **`KernelError.Forbidden` (HTTP `403`)**.
2. **Podgląd przez `Role.Editor` (`as_of = 2500` + `pins["offer:table"] = draft_r3`):**
   - `ReadContext` **automatycznie propaguje czas `as_of = 2500`** do wszystkich powiązanych encji w grafie referencji (`offer:table` → `prod:fiber`), więc edytor widzi jednocześnie draft `R3` tabeli **oraz** przyszłą promocyjną cenę produktu `79.99`!
   - Pole `g_may.cacheable` automatycznie przełącza się na **`false`** (wynik podglądu nigdy nie zatruje publicznego CDN ani cache).
   - Każde pole w wyniku raportuje `src=pin:rev#6` w `FieldOrigin`.
3. **Podgląd po wygaśnięciu (`as_of = 3500`):**
   - Ponieważ promocja miała `effective_until = 3000`, `prod:fiber` bez żadnego crona ani ręcznego rollbacku wraca do ceny **`99.99`**.

---

## Rzeczywisty wynik uruchomienia

```text
=== Example 03: Time-Travel Preview, Pins & RBAC ===
Viewer blocked from future preview (403):   true
Future t=2500 + pin R3 -> cacheable=false, prod:fiber price=79.99
Offer Table fields under pin R3:
  headline = "Oferta Swiatlowodowa"  [scope=PL/pl-PL, src=pin:rev#6, rev=#6]
  row:pro.product = @ref(prod:fiber)  [scope=global, src=live, rev=#3]
  row:pro.cta = "Zgarnij Majowke!"  [scope=PL/pl-PL, src=pin:rev#6, rev=#6]
  row:pro.badge = "HIT LATA (Draft)"  [scope=PL/pl-PL, src=pin:rev#6, rev=#6]
Post-expiry t=3500 -> prod:fiber price=99.99 (promo ended at t=3000)
```

---

## Co ten przykład udowadnia

1. **Podgląd dowolnej encji w dowolnym momencie przyszłości działa deterministycznie** — nawet przez wielopoziomowy graf referencji.
2. **Brak efektu „zatrucia cache”:** podgląd (`as_of != now`, `overlays`, `pins`) zawsze wymusza `cacheable = false` i `Cache-Control: private, no-store` na HTTP.
3. **RBAC działa w samym jądrze:** zwykły `Viewer` nie podejrzy przyszłych promocji ani draftów.

---

## Gdzie szukać w kodzie

- Scenariusz: [`example_03_time_travel_and_pins`](../../examples.blood#L159-L199)
- `ReadContext`, `resolve_entity`, `resolve_graph`: [`engine.blood`](../../engine.blood)
- Ochrona zegara serwera w HTTP (`?now=` ignorowane): [`api_http.blood`](../../api_http.blood)

---

[← Poprzedni: 02. Akceptacje i hotfix](02-approvals-and-hotfixes.md) | [Spis przykładów](README.md) | [Następny: 04. HTTP API, cache i /v1/mget →](04-http-cache-and-mget.md)
