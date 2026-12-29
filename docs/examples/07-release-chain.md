# 07. `ReleaseChain`, reguły akceptacji (`ApprovalRule`), `PreviewToken` i chirurgiczny rollback

> **Uruchom:** `blood run -- example 07` *(lub `blood run -- example chain`)*  
> **Kod:** [`example_07_release_chain_and_rules`](../../examples.blood#L435-L571)

---

## Problem z życia

W prawdziwym e-commerce i telekomie rzadko planujesz tylko jedną przyszłą zmianę. Zwykle na jednej ofercie wisi naraz **cały łańcuch w czasie**:
- `v1` jest dziś Live (`price = 100.00`, `headline = "Fiber 1Gb"`),
- `r_may` ma wejść 1 maja (`t = 1000`): obniżka ceny o **20%** → polityka mówi, że spadek ceny `>= 10%` wymaga akceptacji **CFO**,
- `r_jun` ma wejść 1 czerwca (`t = 2000`): zmiana nagłówka → wymaga akceptacji **`editor_lead`**,
- `ov:weekend` to tymczasowa nakładka czasowa (`t = 500..1500`): dodaje tylko `badge = "WEEKEND"`,
- w międzyczasie ktoś robi **hotfix** na `promo_note` (niekonfliktowy), potem **drugi hotfix** na `headline` (konfliktowy z `r_jun`!),
- a na koniec, **już po wejściu `r_may` w życie**, CFO mówi: *„cofnij `r_may`!”* — ale bez kasowania hotfixa `promo_note`, który wszedł obok!

`ReleaseChain` automatyzuje dokładnie ten łańcuch w czasie wraz ze zbiorem twardych niezmienników (`K2-1`..`K3-3`).

---

## Co dzieje się krok po kroku

```mermaid
flowchart LR
    V1["v1 (Live, t=0)\nprice=100\nheadline='Fiber 1Gb'"]
    HF1["Hotfix (t=100)\npromo_note='Bez ukrytych kosztow'\n(propaguje w przod K2-2!)"]
    MAY["r_may (t=1000)\nprice=80 (-20% -> CFO)\n+ ov:weekend [500..1500) badge='WEEKEND'"]
    JUN["r_jun (t=2000)\nheadline='Summer Fiber 2027'\n(editor_lead)"]

    V1 --> HF1 --> MAY --> JUN
```

1. **Deklaratywne reguły akceptacji i walidatory:**
   - Reguła `big_price_drop`: jeśli `price` spada o `>= 10%` (dokładna arytmetyka `Decimal`!), wymagana jest rola `cfo`.
   - Reguła `headline_editor`: jeśli zmieniło się `headline`, wymagana jest rola `editor_lead`.
   - Walidator `PriceAtMost`: `promo_price` nigdy nie może przekroczyć `price`.
2. **Zatwierdzenie przez `PreviewToken` + idempotentny `CommandRunner`:**
   - Zanim `anna_cfo` podpisze `r_may`, pobiera `ch.preview("r_may")` z kryptograficznym skrótem `PreviewToken` (`pt1:...`).
   - Jeśli w międzyczasie ktoś zmieniłby choć jeden znak w `r_may`, podpis z poprzednim tokenem zostanie **odrzucony** (akceptujesz dokładnie to, co widziałeś na podglądzie!).
   - Wywołanie przechodzi przez `CommandRunner` z kluczem `"cmd-approve-may"` (powtórzenie sieciowe jest bezpieczne i idempotentne).
3. **Niekonfliktowy hotfix (`t = 100`, niezmiennik `K2-2`):**
   - Hotfix dodaje `promo_note = "Bez ukrytych kosztow"`.
   - Zmiana **propaguje się w przód** do `r_may` i `r_jun` **bez unieważniania ich podpisów**, bo nie koliduje z polami zmienianymi przez te wydania!
4. **Nakładka czasowa (`TimeOverlay`, `K2-3`) i `resolve_armed(1200)`:**
   - Nakładka `ov:weekend` działa tylko dla `t ∈ [500, 1500)`.
   - W chwili `t = 1200` silnik składa stan z `r_may` + hotfixa + nakładki i zwraca:
     - `price = 80.00`, `badge = "WEEKEND"`, `promo_note = "Bez ukrytych kosztow"`,
     - oraz **`next_transition = 1500`** (dokładny timestamp wygaśnięcia nakładki — gotowy do obliczenia TTL dla CDN!).
5. **Konfliktowy hotfix (`t = 1100`) i jawne rozwiązanie z `seen_pred`:**
   - Drugi hotfix zmienia `headline` → `r_jun` przechodzi w stan konfliktu, bo też edytowało `headline`.
   - Redaktor pobiera `conflict_info("r_jun")`, rozwiązuje konflikt podając `seen_pred` (ochrona przed wyścigiem!) i uzyskuje nowy podpis `editor_lead`.
6. **Chirurgiczny rollback po wejściu (`revoke("r_may")` o `t = 1300`, `K2-4`/`K3-3`):**
   - `r_may` już weszło o `t = 1000`, ale `ch.revoke(1300, "r_may")` **chirurgicznie cofa cenę do `100.00`**, zachowując nietknięty hotfix `promo_note`!
   - Na końcu cały agregat `ReleaseChain` zapisuje się trwale przez `save_chain` / `load_chain` w `Storage`.

---

## Rzeczywisty wynik uruchomienia

```text
=== Example 07: ReleaseChain, ApprovalRules, PreviewToken & K2-1..K3-3 ===
PreviewToken (r_may): pt1:6261582829992165715 (missing roles: cfo)
resolve_armed(1200):  price=80.00, badge="WEEKEND", hotfix_note="Bez ukrytych kosztow", next_transition=1500
Conflict on r_jun detected (1 field) & resolved with seen_pred + re-approved
Post-entry revoke(r_may) surgical rollback: true, persisted=true (CommandRunner audit=1)
```

---

## Co ten przykład udowadnia

- **Akceptacje nie są „kruche”:** hotfix literówki w innym polu nie zmusza CFO do ponownego klikania 50 przyszłych kampanii (`K2-2`).
- **Akceptacje są „szczelne”:** konflikt na tym samym polu lub edycja wydania natychmiast unieważnia stary `PreviewToken`.
- **Cofnięcie po czasie działa czysto:** rollback usuwa skutki konkretnego wydania, nie cofając zegara dla innych hotfixów.

---

## Gdzie szukać w kodzie

- Scenariusz: [`example_07_release_chain_and_rules`](../../examples.blood#L435-L571)
- Agregat `ReleaseChain` i walidatory: [`chain.blood`](../../chain.blood)
- Reguły `ApprovalRule` i `PreviewToken`: [`rules.blood`](../../rules.blood)
- Znormalizowany silnik czasowy Wzorca C i atomowa idempotentność: [`temporal.blood`](../../temporal.blood), [`storage.blood`](../../storage.blood)
- Formalny model checking `K2-1`..`K3-3`: [`chain_verify_tests.blood`](../../chain_verify_tests.blood)

---

[← Poprzedni: 06. Storage.Kv i awaria](06-kv-storage-and-crash.md) | [Spis przykładów](README.md) | [Następny: 08. JSON Byte Skeletons →](08-json-skeletons.md)
